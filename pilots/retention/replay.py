"""Replay every unique trajectory and re-run every controller without probing or billing."""

import argparse
import csv
import json
import lzma
import multiprocessing
import os
import tempfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from itertools import zip_longest
from pathlib import Path

from discovery import closed_loop, collect, evolution
from discovery.design import check
from evaluator import recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from intent import check as independent
from intent.conditions import Observer
from search import logs
from search.resets import MatchedStarts
from study import register

from . import dataset, export, plan, visibility

OUT = plan.HERE / "replay"
SCOPE = plan.HERE / "REPLAY_RU.md"
MODES = ("physics", "policy")
TASKS = ("peg", "assembly")


def jobs_from(rows):
    jobs = []
    records_seen = set()
    for r in rows:
        digest = r["record"]
        check(int(r["distinct"]) == int(digest not in records_seen), "unique record schedule")
        if digest in records_seen:
            continue
        records_seen.add(digest)
        if r["outcome"] == "interrupted":
            continue
        job = {
            k: r[k]
            for k in ("unit", "stage", "task", "policy", "arm", "version", "record", "outcome")
        }
        job.update({k: int(r[k]) for k in ("seed", "steps", "case", "repeat", "index")})
        job["milestones"] = " ".join(
            key + "=" + r["step_" + key] for key in export.EVENTS[job["task"]] if r["step_" + key]
        )
        jobs.append(job)
    check(jobs and all(j["task"] in TASKS for j in jobs), "replayable episodes")
    return jobs


def schedule(root, mode):
    check(mode in MODES, "known mode")
    tail = dataset.chain(root)
    with (export.OUT / "trials.csv").open(newline="") as f:
        jobs = jobs_from(csv.DictReader(f))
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
        "channel": records.file_hash(Path(visibility.__file__)),
        "code": logs.code_hash(),
    }
    return jobs, binding


def geometry(job, values):
    check(job["stage"] == "test", "geometry on test only")
    return {"case": job["case"], "unit": job["unit"], **independent.condition_episode(job, values)}


def commands(base, job, source):
    item = closed_loop.original(base, job)
    ep = Episode(**item["episode"])
    if visibility.eligible(job):
        return {
            "states": len(ep.state_hashes),
            "channel": visibility.replay(base, job, source, item),
        }
    frames = base / "frames" / job["task"]
    test = job["stage"] == "test"
    env = (
        Observer(collect._env, frames, job["task"])
        if test
        else MatchedStarts(collect._env, frames, replay=True)
    )
    recording.replay(env, ep, item["simulator"])
    result = {"states": len(ep.state_hashes)}
    if test:
        geometry(job, env.values)
        result["values"] = env.values
    return result


def perform(base, job, source, path, context, mode):
    check(not path.exists(), "new replay")
    if mode == "policy":
        closed_loop.execute(base, job, source, path, context)
    else:
        logs.write(path, {"context": context, "case": commands(base, job, source)})


def read_case(path, context):
    entry = logs.read(path)
    check(entry["context"] == context, "replay binding")
    return entry["case"]


def group(root, work, jobs, task, mode, workers, timer, context):
    sources = {}
    for unit in sorted({job["unit"] for job in jobs}):
        saved = dataset.read(root, unit, {"task": task}, "fork")
        sources[unit] = evolution.materialize(saved["data"]["rows"])
    queue = []
    for job in jobs:
        path = work / (job["record"] + ".json")
        key = logs.digest([context, job["record"]])
        if path.exists():
            read_case(path, key)
            continue
        source = None
        if mode == "policy" or visibility.eligible(job):
            source = sources[job["unit"]][job["version"]]
            check(sandbox.identifier(source) == job["policy"], "same source")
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


def payload(path, jobs, binding, work):
    tag = logs.digest(binding)
    with lzma.open(path, "xt", encoding="utf-8", preset=3) as stream:
        for j in jobs:
            key = j["record"]
            case = read_case(work / f"{key}.json", logs.digest([tag, key]))
            line = json.dumps([key, case], separators=(",", ":"), allow_nan=False)
            stream.write(line + "\n")


def items(path, jobs):
    with lzma.open(path, "rt", encoding="utf-8") as stream:
        for j, line in zip_longest(jobs, stream):
            check(j and line and len(line) < 8 * 1024**2, "one line per replay")
            name, case = json.loads(line)
            check(name == j["record"], "same replay order")
            yield j, case


def observed(root, job, case):
    base = root / job["unit"]
    row = closed_loop.inspect(base, job, case)
    saved = closed_loop.original(base, job)
    new = closed_loop.reconstruct(saved, case)
    a, b = saved["episode"]["actions"], new["episode"]["actions"]
    length = min(len(a), len(b))
    if a == b:
        category = "same_commands"
    elif a[:length] == b[:length]:
        category = "length_only"
    else:
        category = "command_change"
    state_a = saved["episode"]["state_hashes"]
    state_b = new["episode"]["state_hashes"]
    return {
        **row,
        "commands": category,
        "same_prefix_states": state_a[: length + 1] == state_b[: length + 1],
        "repeat_success": new["success"],
        "repeat_milestones": " ".join(
            f"{k}={v}" for k, v in sorted(new["episode"]["milestones"].items())
        ),
    }


def audit(root, mode, dest=OUT, work=None):
    """Regenerate checks and every table from the sealed inputs and the delta stream."""
    jobs, binding = schedule(root, mode)
    blob = dest / f"{mode}.jsonl.xz"
    receipt = dest / f"{mode}.json"
    if work:
        stamp = logs.read(work / "done.json")
        check(
            stamp["binding"] == binding and stamp["timing"] == logs.read(work / "timing.json"),
            "correct completion",
        )
        dest.mkdir(exist_ok=True, parents=True)
        if not blob.exists():
            with tempfile.TemporaryDirectory(dir=dest) as tmp:
                temp = Path(tmp) / blob.name
                payload(temp, jobs, binding, work)
                check(temp.stat().st_size < 45 * 1024**2, "portable size")
                temp.rename(blob)
    else:
        stamp = logs.read(receipt)
        check(
            stamp["binding"] == binding and stamp["sha256"] == records.file_hash(blob),
            "same replay",
        )
    check(not stamp["timing"]["running"] and stamp["timing"]["active_s"] > 0, "timing")
    table = []
    probes = []
    tag = logs.digest(binding)
    states = 0
    for job, detail in items(blob, jobs):
        if work:
            key = job["record"]
            check(
                detail == read_case(work / (key + ".json"), logs.digest([tag, key])), "same delta"
            )
        if mode == "policy":
            table.append(observed(root, job, detail))
        else:
            check(detail["states"] == job["steps"] + 1, "reset and every executed command")
            states += detail["states"]
            if job["stage"] == "test":
                table.append(geometry(job, detail["values"]))
            elif visibility.eligible(job):
                probes.append(visibility.measure(root, job, detail))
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
        export.write(dest, "visibility", probes, bool(work))
        totals = {
            "states": states,
            "test_trajectories": len(table),
            "visibility": records.file_hash(dest / "visibility.csv"),
            "investigated": len(probes),
            **{k: sum(r[k] for r in probes) for k in ("paired", "recovered", "changed")},
        }
    report = {
        "binding": binding,
        "timing": stamp["timing"],
        "summary": totals,
        "sha256": records.file_hash(blob),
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
    work = args.work or plan.ROOT.parent / ("retention-check-" + args.mode)
    if args.action == "run":
        run(args.root, work, args.mode)
    else:
        audit(args.root, args.mode, args.out, work if args.action == "save" else None)


if __name__ == "__main__":
    main()
