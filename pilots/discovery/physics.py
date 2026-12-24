"""Replay every distinct recorded episode from the archive. No controller is executed."""

import argparse
import hashlib
import json
import lzma
import math
import multiprocessing
import re
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import cache
from pathlib import Path

from evaluator import recording
from evaluator.rollout import Episode
from experiments import records
from search import logs
from search.resets import MatchedStarts

from . import check, collect, examples, reference, results, sensors
from . import design as d

OUT = d.HERE / "physics.json"


@cache
def engineering():
    raw = reference.DATA.read_bytes()
    info = logs.read(reference.SUMMARY)
    d.check(hashlib.sha256(raw).hexdigest() == info["sha256"], "reference file")
    entries = json.loads(lzma.decompress(raw))
    d.check([x["binding"]["seed"] for x in entries] == info["seeds"], "reference inputs")
    return entries


def distinct(rows):
    seen = {}
    for row in rows:
        digest = row["record"]
        if not digest:
            d.check(row["stage"] == "test" and row["unavailable"] == "True", "empty selection")
            continue
        d.check(re.fullmatch(r"[a-f0-9]{64}", digest) is not None, "record digest")
        job = {
            "stage": row["stage"],
            "task": row["task"],
            "seed": int(row["seed"]),
            "policy": row["policy"],
            "record": digest,
            "steps": int(row["steps"]),
            "outcome": row["outcome"],
        }
        d.check(
            job["outcome"] != "interrupted" and seen.setdefault(digest, job) == job, "unique replay"
        )
    return list(seen.values())


def schedule():
    check.verify()
    tasks = distinct(examples.load())
    for i, item in enumerate(engineering()):
        ep = item["result"]["episode"]
        tasks.append(
            {
                "stage": "reference",
                "task": "peg",
                "seed": ep["seed"],
                "policy": reference.PIN,
                "record": logs.digest(item),
                "steps": len(ep["actions"]),
                "outcome": ep["outcome"],
                "ref_index": i,
            }
        )
    d.check(len({t["record"] for t in tasks}) == len(tasks), "one replay per journal record")
    return tasks


def summary(jobs):
    counts = {}
    for stage in (*d.STAGES, "reference"):
        receipt = logs.read(reference.SUMMARY if stage == "reference" else d.RECEIPTS[stage])
        for task in ("peg",) if stage == "reference" else d.TASKS:
            group = [j for j in jobs if j["stage"] == stage and j["task"] == task]
            commands = sum(j["steps"] for j in group)
            wins = sum(j["outcome"] == "success" for j in group)
            errors = sum(j["outcome"] in sensors.FAULTS for j in group)
            if stage == "reference":
                d.check(wins == receipt["wins"], "engineering benchmark")
                expected = receipt
                n = expected["n"]
            else:
                expected = receipt["tasks"][task]
                n = expected["distinct"]
            d.check(
                (len(group), commands, errors) == (n, expected["commands"], expected["faults"]),
                "replay coverage",
            )
            counts[f"{stage}/{task}"] = {
                "records": len(group),
                "actions": commands,
                "states": len(group) + commands,
                "success": wins,
                "fault_prefixes": errors,
                "jobs": logs.digest(group),
            }
    return {
        "test": logs.digest(logs.read(d.RECEIPTS["test"])),
        "reference": logs.digest(logs.read(reference.SUMMARY)),
        "evaluator": logs.code_hash(),
        "verification_code": records.file_hash(Path(__file__)),
        "groups": counts,
    }


def replay(root, job):
    key, stage = job["task"], job["stage"]
    if stage == "reference":
        item = engineering()[job["ref_index"]]
    else:
        path = collect.path_for(root / stage / key, job["policy"], job["seed"])
        item = logs.read(path)
    d.check(logs.digest(item) == job["record"], "original replay input")
    result = item["result"]
    ep = Episode(**result["episode"])
    d.check(
        (result["policy"], ep.task, ep.seed, ep.outcome, len(ep.actions))
        == (job["policy"], d.TASKS[key], job["seed"], job["outcome"], job["steps"]),
        "original replay identity",
    )
    env = MatchedStarts(collect._env, root / "frames" / key, replay=True)
    recording.replay(env, ep, result["simulator"])
    return job["record"]


def run_group(root, work, jobs, key, workers, timer, context):
    def marker(job):
        return work / (job["record"] + ".json")

    needed = []
    for job in jobs:
        path = marker(job)
        if path.exists():
            d.check(logs.read(path) == {"verified": job, "context": context}, "valid checkpoint")
        else:
            needed.append(job)
    if not needed:
        return
    accepted = len(jobs) - len(needed)
    queue = iter(needed)
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=collect.initialize,
        initargs=(key,),
    ) as pool:
        pending = {}
        while True:
            while len(pending) < workers and not (work / "PAUSE").exists():
                job = next(queue, None)
                if job is None:
                    break
                pending[pool.submit(replay, root, job)] = job
            if not pending:
                break
            for f in wait(pending, return_when=FIRST_COMPLETED)[0]:
                job = pending.pop(f)
                try:
                    d.check(f.result() == job["record"], "matching trajectory")
                except Exception as exc:
                    raise RuntimeError(f"Replay failure for {job}") from exc
                logs.write(marker(job), {"verified": job, "context": context})
                accepted += 1
                if accepted % 32 == 0 or accepted == len(jobs):
                    timer.checkpoint()
                    print(key, accepted, "/", len(jobs), "verified", flush=True)
    if accepted != len(jobs):
        raise collect.Paused("Physical verification paused between episodes")


def run(root, work, jobs, expected, workers):
    if not work.exists():
        work.mkdir(parents=True)
    with logs.locked(work):
        binding = work / "inputs.json"
        if not binding.exists():
            d.check({p.name for p in work.iterdir()} == {".lock"}, "fresh replay directory")
            logs.write(binding, expected)
        d.check(logs.read(binding) == expected, "same inputs and verifier")
        for name, value in results.generate(root).items():
            d.check((results.DATA / name).read_bytes() == value, "full journal reconstruction")
        ref = logs.read(reference.SUMMARY)
        ref.pop("sha256")
        d.check(reference.analyze(root, engineering(), ref["timing"]) == ref, "engineering journal")
        with records.ActiveTimer(work) as timer:
            for key in d.TASKS:
                subset = [j for j in jobs if j["task"] == key]
                run_group(root, work, subset, key, workers, timer, logs.digest(expected))
        return logs.read(work / "timing.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify", action="store_true", help="Recount the published coverage without simulation"
    )
    mode.add_argument(
        "--work", type=Path, help="Run or resume full simulation in a separate checkpoint directory"
    )
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    jobs = schedule()
    expected = summary(jobs)
    if args.work:
        timing = run(args.root, args.work, jobs, expected, args.workers)
        if not args.out.exists():
            logs.write(args.out, {**expected, "timing": timing})
    data = logs.read(args.out)
    timing = data.pop("timing")
    d.check(
        not timing["running"] and math.isfinite(timing["active_s"]) and timing["active_s"] > 0,
        "timer",
    )
    d.check(data == expected, "verification receipt")
    print(
        len(jobs),
        "distinct episodes,",
        sum(j["steps"] for j in jobs),
        "executed commands including the reference",
    )


if __name__ == "__main__":
    main()
