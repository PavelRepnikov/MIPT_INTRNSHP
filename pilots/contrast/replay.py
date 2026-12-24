"""Reproduce the commands in physics and run the frozen programs independently."""

import argparse
import csv
import multiprocessing
import os
import tempfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import nullcontext
from itertools import batched
from pathlib import Path

from discovery import closed_loop, collect, probes
from discovery.design import check
from evaluator import recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from retention import replay as storage
from search import logs
from study import register

from . import credit, dataset, export, plan, reach, timeline

OUT = plan.HERE / "replay"
SCOPE = plan.HERE / "REPLAY_RU.md"
MODES = ("physics", "policy")
TASKS = ("peg", "assembly")
BATCH = 384


def trials():
    with (export.OUT / "trials.csv").open(newline="") as stream:
        yield from csv.DictReader(stream)


def specifications(root):
    return {
        path: reach.prepare(dataset.read(root, path, unit, "fork")["data"]["rows"])[1]
        for path, unit in dataset.units().items()
    }


def schedule(root, mode):
    check(mode in MODES, "known mode")
    tail = dataset.chain(root)
    jobs = storage.jobs_from(trials())
    binding = {
        "study": plan.ID,
        "mode": mode,
        "registration": logs.digest(logs.read(plan.LOCK)),
        "result": tail,
        "jobs": logs.digest(jobs),
        "count": len(jobs),
        "steps": sum(j["steps"] for j in jobs),
        "workers": plan.WORKERS,
        "cpu": list(plan.CPUS),
        "implementation": records.file_hash(Path(__file__)),
        "scope": records.file_hash(SCOPE),
        "export": records.file_hash(Path(export.__file__)),
        "timeline": records.file_hash(Path(timeline.__file__)),
        "reach": records.file_hash(Path(reach.__file__)),
        "parser": records.file_hash(reach.PARSER),
        "sites": logs.digest(specifications(root)) if mode == "physics" else None,
        "storage": records.file_hash(Path(storage.__file__)),
        "tables": records.file_hash(export.OUT / "trials.csv"),
        "code": logs.code_hash(),
    }
    return jobs, binding


def commands(base, job, source):
    item = closed_loop.original(base, job)
    ep = Episode(**item["episode"])
    check(bool(source) == (job["arm"] != "anchor"), "diagnostic assignment")
    with probes.worker(ep.task, source) if source else nullcontext(None) as shadow:
        env = timeline.Capture(collect._env, base / "frames" / job["task"], job["task"], shadow)
        recording.replay(env, ep, item["simulator"])
        result = {
            "states": len(ep.state_hashes),
            "frames": bytes(env.bits).hex(),
            "values": env.values,
        }
        if shadow is not None:
            result["reach"] = reach.encode(shadow.finish(ep.actions), job["steps"])
    timeline.frames(job, result)
    timeline.geometry(job, result["values"])
    return result


def perform(base, job, source, path, context, mode):
    check(not path.exists(), "new replay")
    if mode == "policy":
        closed_loop.execute(base, job, source, path, context)
    else:
        logs.write(path, {"context": context, "case": commands(base, job, source)})


def group(root, work, jobs, task, mode, workers, timer, context):
    sources = {}
    for unit in sorted({job["unit"] for job in jobs}):
        saved = dataset.read(root, unit, {"task": task}, "fork")
        rows = saved["data"]["rows"]
        sources[unit] = credit.materialize(rows) if mode == "policy" else reach.prepare(rows)[0]
    queue = []
    for job in jobs:
        path = work / (job["record"] + ".json")
        key = logs.digest([context, job["record"]])
        if path.exists():
            storage.read_case(path, key)
            continue
        source = None
        if mode == "policy":
            source = sources[job["unit"]][job["version"]]
            check(sandbox.identifier(source) == job["policy"], "same source")
        elif job["arm"] != "anchor":
            source = sources[job["unit"]][job["version"]]
        queue.append((root / job["unit"], job, source, path, key, mode))
    if not queue:
        return
    done = len(jobs) - len(queue)
    print(mode, task, "completed", done, "remaining", len(queue), flush=True)
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=collect.initialize,
        initargs=(task,),
    ) as pool:
        sent = 0
        pending = set()
        while done < len(jobs):
            if (work / "PAUSE").exists():
                for f in pending:
                    f.result()
                raise collect.Paused("Stopped between replay episodes")
            while sent < len(queue) and len(pending) < workers:
                pending.add(pool.submit(perform, *queue[sent]))
                sent += 1
            finished, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in finished:
                future.result()
            before = done
            done += len(finished)
            if before // 20 != done // 20 or done == len(jobs):
                timer.checkpoint()
                print(mode, task, f"{done}/{len(jobs)}", round(timer.active_s, 1), flush=True)


def run(root, work, mode):
    plan.history("test")
    check(register.machine() == logs.read(plan.LOCK)["machine"], "registered runtime")
    check(os.sched_getaffinity(0) == set(plan.CPUS), "registered CPU set")
    jobs, binding = schedule(root, mode)
    work.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        marker = work / "inputs.json"
        if not marker.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "unused directory")
            logs.write(marker, binding)
        check(logs.read(marker) == binding, "replay inputs")
        if (work / "done.json").exists():
            check(logs.read(work / "done.json")["binding"] == binding, "completed run")
            return
        with records.ActiveTimer(work) as timer:
            for task in TASKS:
                subset = [j for j in jobs if j["task"] == task]
                group(root, work, subset, task, mode, plan.WORKERS, timer, logs.digest(binding))
        timing = logs.read(work / "timing.json")
        logs.write(work / "done.json", {"binding": binding, "timing": timing})


def portion(dest, mode, i, jobs, binding, work):
    blob = dest / f"{mode}-{i:03}.jsonl.xz"
    if work and not blob.exists():
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            temp = Path(tmp) / blob.name
            storage.payload(temp, jobs, binding, work)
            check(temp.stat().st_size <= 45 * 1024**2, "portable size")
            temp.rename(blob)
    check(not blob.is_symlink() and blob.stat().st_size <= 45 * 1024**2, "local shard")
    return blob, {"name": blob.name, "jobs": len(jobs), "sha256": records.file_hash(blob)}


def audit(root, mode, dest=OUT, work=None):
    """Check all independent episodes, including exact outcomes of fresh executions."""
    jobs, binding = schedule(root, mode)
    if work:
        stamp = logs.read(work / "done.json")
        check(stamp["timing"] == logs.read(work / "timing.json"), "completion")
        dest.mkdir(exist_ok=True, parents=True)
    else:
        stamp = logs.read(dest / f"{mode}.json")
    check(
        stamp["binding"] == binding
        and not stamp["timing"]["running"]
        and stamp["timing"]["active_s"] > 0,
        "inputs and duration",
    )
    tag = logs.digest(binding)
    rows = {r["record"]: r for r in trials() if int(r["distinct"])}
    table, alignment, parts = [], [], []
    states = 0
    reach_table = []
    if mode == "physics":
        specs = specifications(root)
        check(logs.digest(specs) == binding["sites"], "statement map")
        export.write(dest, "sites", specs, bool(work))
    for i, batch in enumerate(batched(jobs, BATCH), 1):
        blob, meta = portion(dest, mode, i, batch, binding, work)
        parts.append(meta)
        if not work:
            check(stamp["parts"][i - 1] == meta, "pinned repeat shard")
        for job, detail in storage.items(blob, batch):
            key = job["record"]
            if work:
                source = storage.read_case(work / (key + ".json"), logs.digest([tag, key]))
                check(detail == source, "exact repeat")
            if mode == "policy":
                table.append(storage.observed(root, job, detail))
            else:
                check(("reach" in detail) == (job["arm"] != "anchor"), "new program only")
                if "reach" in detail:
                    spec = specs[job["unit"]][job["version"][0]]
                    original = closed_loop.original(root / job["unit"], job)
                    reach_table.append(
                        reach.describe(job, spec, detail["reach"], original, rows[key])
                    )
                alignment.append(timeline.alignment(job, detail, rows[key]))
                table.append(timeline.geometry(job, detail["values"]))
                states += detail["states"]
        print("checked", mode, i, len(table), flush=True)
    check(
        {x.name for x in dest.glob(f"{mode}-*.jsonl.xz")} == {p["name"] for p in parts},
        "complete shard list",
    )
    label = "policy" if mode == "policy" else "geometry"
    export.write(dest, label, table, bool(work))
    if mode == "policy":
        totals = {
            "match": sum(t["match"] for t in table),
            "same_success": sum(t["same_success"] for t in table),
            "same_prefix_states": sum(t["same_prefix_states"] for t in table),
            **{
                kind: sum(t["commands"] == kind for t in table)
                for kind in ("same_commands", "length_only", "command_change")
            },
        }
    else:
        export.write(dest, "alignment", alignment, bool(work))
        export.write(dest, "reach", reach_table, bool(work))
        totals = {
            "states": states,
            "alignment": records.file_hash(dest / "alignment.csv"),
            "trajectories": len(table),
            "reach": records.file_hash(dest / "reach.csv"),
            "matched": sum(r["status"] == "matched" for r in reach_table),
            "shadows": len(reach_table),
        }
    report = {
        "binding": binding,
        "timing": stamp["timing"],
        "summary": totals,
        "parts": parts,
        "table": records.file_hash(dest / (label + ".csv")),
    }
    export.write(dest, mode, report, bool(work))
    print(mode, len(jobs), totals, report["timing"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "save", "audit"))
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    work = args.work or plan.ROOT.parent / ("contrast-check-" + args.mode)
    if args.action == "run":
        run(args.root, work, args.mode)
    else:
        audit(args.root, args.mode, args.out, work if args.action == "save" else None)


if __name__ == "__main__":
    main()
