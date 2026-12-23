"""Did DeepSeek's four-angle retry run? Observe its state only during action playback."""

import argparse
import multiprocessing
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

from discovery import closed_loop, collect, evolution, movies, probes
from discovery.design import check
from evaluator import recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from search import logs

from . import analysis, dataset, export, plan

SCOPE = plan.HERE / "RETRY_RU.md"
OUT = plan.HERE / "retry"
UNIT = plan.name(3, 2)
LABELS = ("F.0", "F.1", "F.2")
# Phase 21 uses the tool height on entry. Read its upper threshold before rounding.
# Only the separately scored commands saved in the episode are executed.
OBSERVE = b"""
__old=act
def act(obs):
    before=mem.get("phase",0)
    high=int(before==21 and float(_tool(obs)[0][2])>=0.038+0.060+0.012)
    answer=__old(obs)
    trace(254,before,mem.get("phase",0),mem.get("attempt",0),len(mem.get("cand",[])),high)
    return answer
"""


def schedule(root):
    rows = logs.read(root / UNIT / "fork/assembly/seal.json")["data"]["rows"]
    code = evolution.materialize(rows)
    cases = []
    for trial in analysis.table(export.OUT, "trials"):
        if (
            trial["unit"] == UNIT
            and trial["version"] in LABELS
            and trial["stage"] in ("fork", "validation")
        ):
            check(
                trial["outcome"] != "interrupted" and trial["task"] == "assembly",
                "saved F trajectory",
            )
            cases.append({k: v for k, v in trial.items() if not k.startswith("step_")})
    check(
        len(cases) == 66
        and len({(t["seed"], t["version"]) for t in cases}) == 66
        and len({t["seed"] for t in cases}) == 22,
        "three versions on all 22 starts",
    )
    return [(job, code[job["version"]]) for job in cases]


def compress(signal):
    # All fields are small integers. Keep contiguous runs with identical payloads.
    values = []
    for n, (step, tag, *nums) in enumerate(signal["events"]):
        check(
            n == step
            and tag == 254
            and len(nums) == 6
            and not nums[-1]
            and all(int(x) == x for x in nums),
            "one state observation per action",
        )
        values.append([int(x) for x in nums[:-1]])
    return {
        "status": signal["status"],
        "seconds": signal["seconds"],
        "runs": [[sum(1 for _ in seq), *key] for key, seq in groupby(values)],
    }


def observe(root, job, source):
    check(sandbox.identifier(source) == job["policy"], "program identity")
    base = root / UNIT
    item = closed_loop.original(base, job)
    ep = Episode(**item["episode"])
    with probes.worker(ep.task, source + OBSERVE) as observer:
        env = movies.Instrumented(collect._env, base / "frames/assembly", observer)
        recording.replay(env, ep, item["simulator"])
        signal = observer.finish(ep.actions)
    return {"record": job["record"], **compress(signal)}


def report(observation, hand):
    status = observation["status"]
    check(status in {"matched", "diverged", "unavailable"}, "shadow status")
    result = dict.fromkeys(
        ("descents", "triggers", "retries", "release", "final", "checked", "min_mm", "above")
    )
    result["observer"] = status
    length = len(hand) - 1
    runs = observation["runs"]
    if status != "matched":
        check(not runs, "ignore all mismatched commands")
        return result
    check(
        sum(r[0] for r in runs) == length and all(0 < r[0] <= length for r in runs),
        "one phase per action",
    )
    seq = [r[1:] for r in runs for _ in range(r[0])]
    prev = 0
    for before, after, attempt, size, high in seq:
        check(
            0 <= before == prev <= 25
            and 0 <= after <= 25
            and size in (0, 1, 4)
            and 0 <= attempt <= size
            and high in (0, 1)
            and (not high or (before == 21 and after == 21)),
            "consistent phase path and retry threshold",
        )
        prev = after
    inspected = [i for i, t in enumerate(seq) if t[0] == 21]
    return {
        **result,
        "descents": sum(t[:2] == [20, 21] for t in seq),
        "triggers": sum(t[:2] == [21, 25] for t in seq),
        "retries": sum(t[:2] == [25, 20] for t in seq),
        "release": int(any(t[0] == 22 for t in seq)),
        "final": prev,
        "checked": len(inspected),
        "min_mm": min((hand[i][2] for i in inspected), default=None),
        "above": sum(seq[i][4] for i in inspected),
    }


def counts(table):
    per_arm = defaultdict(list)
    by_scene = {}
    for t in table:
        per_arm[t["stage"], t["version"]].append(t)
        by_scene[t["seed"], t["version"]] = t
    summary = []
    for (stage, label), rows in sorted(per_arm.items()):
        matched = [r for r in rows if r["observer"] == "matched"]
        aligned = [by_scene[t["seed"], "F.0"] for t in rows]
        summary.append(
            {
                "stage": stage,
                "version": label,
                "total": len(rows),
                "matched": len(matched),
                **{
                    tag: sum(t[tag] > 0 for t in matched)
                    for tag in ("descents", "triggers", "retries", "release")
                },
                "multiple": sum(t["descents"] > 1 for t in matched),
                "end_in_descent": sum(t["final"] == 21 for t in matched),
                "checked_steps": sum(t["checked"] for t in matched),
                "above_steps": sum(t["above"] for t in matched),
                "min_mm": min((t["min_mm"] for t in matched if t["checked"]), default=None),
                **{
                    f"same_{k}": sum(a[k] == b[k] for a, b in zip(rows, aligned, strict=True))
                    for k in ("motion", "states")
                },
                "success": sum(t["success"] for t in rows),
            }
        )
    return summary


def study(root=plan.ROOT, dest=OUT, run=False):
    jobs = schedule(root)
    meta = {
        "main_result": dataset.chain(root),
        "jobs": logs.digest([j for j, _ in jobs]),
        "method": records.file_hash(Path(__file__)),
        "scope": records.file_hash(SCOPE),
    }
    sample = dest / "sample.json"
    if run and not sample.exists():
        plan.history("test")
        dest.mkdir(exist_ok=True, parents=True)
        with logs.locked(dest):
            with (
                records.ActiveTimer(dest) as timer,
                ProcessPoolExecutor(
                    max_workers=plan.WORKERS,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=("assembly",),
                ) as pool,
            ):
                todo = [pool.submit(observe, root, job, src) for job, src in jobs]
                signals = []
                for i, f in enumerate(todo, 1):
                    signals.append(f.result())
                    if i % 6 == 0:
                        print("Check F", i, flush=True)
                        timer.checkpoint()
            logs.write(
                sample,
                {"inputs": meta, "signals": signals, "timer": logs.read(dest / "timing.json")},
            )
    saved = logs.read(sample)
    check(meta == saved["inputs"], "bound retry sample")
    table = []
    for (job, _), measured in zip(jobs, saved["signals"], strict=True):
        check(measured["record"] == job["record"], "paired signal")
        item = closed_loop.original(root / UNIT, job)
        check(
            all(
                logs.digest(item["episode"][k]) == job[key]
                for k, key in (("actions", "motion"), ("state_hashes", "states"))
            ),
            "motion and state identity",
        )
        table.append({**job, **report(measured, item["hand"])})
    totals = counts(table)
    export.write(dest, "counts", totals, run)
    export.write(dest, "episodes", table, run)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    for row in study(args.root, args.out, args.run):
        print(row)


if __name__ == "__main__":
    main()
