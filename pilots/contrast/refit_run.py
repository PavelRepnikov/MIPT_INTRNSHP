"""Measure completed public peg refits in a separate worker during recorded playback."""

import argparse
import json
import lzma
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from discovery import closed_loop, collect, probes
from discovery.design import check
from evaluator import protocol, recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from retention.replay import jobs_from
from search import logs
from study import register

from . import check as independent
from . import credit, dataset, plan, refits, replay, timeline

# This suffix only runs in the isolated diagnostic worker. A Python return
# callback on the *existing* tracker avoids maintaining a second implementation
# of its thresholds, masks, plane fit or visibility tests. The original action
# and return value are left untouched. No other function's locals are read.
REPORT = b"""
def __instrument(original, controller):
    import sys
    step = -1
    first = None
    samples = []
    code = original.track_peg.__code__

    def observe(frame, event, result):
        if event != 'return' or frame.f_code is not code:
            return
        local = frame.f_locals
        line = frame.f_lineno
        flags = 0
        if first is not None:
            at, pose, half = first
            expected = local["expected"]
            flags = int(np.array_equal(expected[:3,3], pose[:3,3]))
            flags += 2 * int(np.array_equal(expected, pose))
            flags += 4 * int(np.array_equal(local["half"], half))
            flags += 8 * (at + 1)
        samples.append((line + 512 * flags, len(local["points"]), int(local["keep"].sum())))

    class Meter:
        def __getattr__(self, key):
            return getattr(original, key)
        def landmarks(self, obs, name):
            nonlocal first
            result = original.landmarks(obs, name)
            if name == 'peg' and result is not None and first is None:
                first = (step, result['pose'].copy(), result['half'].copy())
            return result
        def track_peg(self, *a, **kw):
            callback = sys.getprofile()
            prior = len(samples)
            try:
                sys.setprofile(observe)
                result = original.track_peg(*a, **kw)
            except BaseException:
                del samples[prior:]
                raise
            finally:
                sys.setprofile(callback)
            if len(samples) != prior + 1 or ((samples[-1][0] & 511) == 260) != (result is not None):
                samples.append((1, 0, 0))
            return result

    def measured(obs):
        global __note
        nonlocal step
        step += 1
        samples.clear()
        action = controller(obs)
        if len(samples) > 2:
            raise ValueError()
        __note = ((253,) + tuple(x / 1024.0 for event in samples for x in event)) if samples else ()
        return action

    return Meter(), measured
robot, act = __instrument(robot, act)
"""


def instrument(source):
    check(len(source + REPORT + probes.SUFFIX) <= protocol.MAX_SOURCE, "bounded diagnostic")
    return source + REPORT


def unpack(log):
    check(log["status"] == "matched", "independent shadow commands")
    events = []
    for step, tag, *floats in log["events"]:
        check(tag == 253 and len(floats) == 6, "refit packet")
        values = [v * 1024 for v in floats]
        check(all(int(v) == v and 0 <= v < (1 << 20) for v in values), "exact words")
        check(values[0] and (values[3] or not any(values[3:])), "refit padding")
        for i in range(0, 6 if values[3] else 3, 3):
            events.append([step, *map(int, values[i : i + 3])])
    return events


def measure(args):
    base, job, source, dest, context = args
    item = closed_loop.original(base, job)
    ep = Episode(**item["episode"])
    check(sandbox.identifier(source) == job["policy"], "admitted source")
    with probes.worker(ep.task, instrument(source)) as observer:
        env = timeline.Capture(collect._env, base / "frames/peg", "peg", observer)
        recording.replay(env, ep, item["simulator"])
        log = observer.finish(ep.actions)
        data = {
            "status": log["status"],
            "events": unpack(log),
            "seconds": log["seconds"],
            "motion": logs.digest(observer.predicted),
            "states": logs.digest(ep.state_hashes),
            "frames": bytes(env.bits).hex(),
        }
    check(not dest.exists(), "new tracker record")
    logs.write(dest, {"context": context, "data": data})


def schedule(root):
    plan.history("test")
    names, binding = refits.inputs()
    meta = logs.read(replay.OUT / "physics.json")["binding"]
    check(
        dataset.chain(root) == meta["result"] and logs.code_hash() == meta["code"],
        "unchanged registered experiment",
    )
    jobs = [job for job in jobs_from(replay.trials()) if job["record"] in names]
    check({j["record"] for j in jobs} == names and len(jobs) == len(names), "full schedule")
    return jobs, binding


def run(root, work):
    jobs, binding = schedule(root)
    check(register.machine() == logs.read(plan.LOCK)["machine"], "registered runtime")
    check(os.sched_getaffinity(0) == set(plan.CPUS), "registered CPU set")
    sources = {}
    for unit in sorted({j["unit"] for j in jobs}):
        rows = dataset.read(root, unit, {"task": "peg"}, "fork")["data"]["rows"]
        sources[unit] = credit.materialize(rows)

    work.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        marker = work / "inputs.json"
        if not marker.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "unused directory")
            logs.write(marker, binding)
        check(logs.read(marker) == binding, "same measurement inputs")
        queue = []
        for j in jobs:
            dest = work / (j["record"] + ".json")
            key = logs.digest([binding, j["record"]])
            if dest.exists():
                check(logs.read(dest)["context"] == key, "same trial")
            else:
                source = sources[j["unit"]][j["version"]]
                queue.append((root / j["unit"], j, source, dest, key))
        if queue:
            with (
                records.ActiveTimer(work) as timer,
                ProcessPoolExecutor(
                    max_workers=plan.WORKERS,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=("peg",),
                ) as pool,
            ):
                for i, _ in enumerate(pool.map(measure, queue), len(jobs) - len(queue) + 1):
                    if i % 25 == 0 or i == len(jobs):
                        timer.checkpoint()
                        print(f"refits {i}/{len(jobs)}", round(timer.active_s, 1), flush=True)


def save(root, work):
    jobs, binding = schedule(root)
    with logs.locked(work):
        check(logs.read(work / "inputs.json") == binding, "same measurements")
        timing = logs.read(work / "timing.json")
        check(not timing["running"], "finished session")
        data = {}
        for j in jobs:
            record = j["record"]
            entry = logs.read(work / (record + ".json"))
            check(entry["context"] == logs.digest([binding, record]), "same trial")
            data[record] = entry["data"]
    packet = {"binding": binding, "timing": timing, "data": data}
    raw = json.dumps(
        {**packet, "checksum": logs.digest(packet)},
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    return raw


def comparable(raw):
    """A fresh session must reproduce every datum except its own timings."""
    packet = independent.signed(raw)
    check(not packet.pop("timing")["running"], "finished playback")
    for record in packet["data"].values():
        record.pop("seconds")
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "save", "audit", "compare"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        run(args.root, args.work)
        return
    path = plan.HERE / refits.PACK
    raw = save(args.root, args.work)
    if args.command == "save" and not path.exists():
        with path.open("xb") as f:
            f.write(lzma.compress(raw))
    rows, times = refits.audit(save=args.command == "save")
    published = lzma.decompress(path.read_bytes())
    if args.command == "compare":
        check(comparable(raw) == comparable(published), "same measurements excluding clocks")
    else:
        check(published == raw, "same measurements")
    print(refits.summarize(rows), times)


if __name__ == "__main__":
    main()
