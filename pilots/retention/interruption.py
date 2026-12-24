"""Sensitivity of the original validation choice to the four interrupted assignments."""

import argparse
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

from discovery import collect, evolution, sensors
from discovery.design import check
from evaluator import sandbox
from experiments import records
from search import logs
from search.resets import MatchedStarts

from . import check as independent
from . import credit, dataset, export, plan

SCOPE = plan.HERE / "INTERRUPTION_RU.md"
OUT = plan.HERE / "interruption"
UNIT = plan.name(3, 1)
TASK = "assembly"
SPEC = (("B.0", 1165197747), ("D.1", 434259157), ("D.2", 994790061), ("H.1", 994790061))
CLASSES = ("interrupted", "truncated", "success")
FIELDS = ("new", "protected")


def apply(rows, original, cells, outcomes):
    # The validation rank uses exactly the success and fault indicators.
    copy = {k: list(v) for k, v in original.items()}
    for (name, index), value in zip(cells, outcomes, strict=True):
        check(copy[name][index]["result"] == "interrupted", "only unobserved episodes")
        copy[name][index] = {"result": value}
    selection = credit.elect(rows, copy)
    check(selection == independent.select(rows, copy), "two matching ranks")
    return selection


def changed(a, b):
    return {f"{p}_{k}": int(a[p][k] != b[p][k]) for p in FIELDS for k in plan.ARMS}


def sensitivity(rows, original, cells, rerun):
    frozen = credit.elect(rows, original)
    after = apply(rows, original, cells, rerun)
    trials = []
    for outcomes in product(CLASSES, repeat=len(cells)):
        selection = apply(rows, original, cells, outcomes)
        trials.append(
            {
                **{f"status_{name}": v for (name, _), v in zip(cells, outcomes, strict=True)},
                **{f"{p}_{k}": selection[p][k] for p in FIELDS for k in plan.ARMS},
                **{f"change_{k}": v for k, v in changed(frozen, selection).items()},
            }
        )
    diffs = changed(frozen, after)
    return {
        "original": frozen,
        "rerun": after,
        "changed": diffs,
        "combinations": len(trials),
        "changes": {k: sum(t["change_" + k] for t in trials) for k in diffs},
        "observed": dict(zip((k for k, _ in cells), rerun, strict=True)),
    }, trials


def observe(frames, job, source):
    check(sandbox.identifier(source) == job["policy"], "unchanged source")
    env = MatchedStarts(collect._env, frames, replay=True)
    return sensors.evaluate(env, source, job["seed"])


def schedule(root):
    result = dataset.chain(root)
    base = root / UNIT
    rows = logs.read(base / "fork" / TASK / "seal.json")["data"]["rows"]
    seal = logs.read(base / "validation" / TASK / "seal.json")
    scores = seal["data"]["scores"]
    seeds = dataset.units()[UNIT]["panels"]["validation"]
    missing = {
        (name, seeds[i])
        for name, entries in scores.items()
        for i, t in enumerate(entries)
        if t["result"] == "interrupted"
    }
    check(set(SPEC) == missing, "four specified validation misses")
    variants = dataset.versions(rows)
    jobs = []
    for name, seed in SPEC:
        version = variants[name][1]
        packet = logs.read(collect.path_for(base / "validation" / TASK, version["policy"], seed))
        job = packet["binding"]
        check(
            packet["result"] is None
            and job["stage"] == "validation"
            and job["policy"] == version["policy"]
            and job["seed"] == seed
            and job["previous"] == seal["previous"]
            and job["task"] == TASK
            and not job["probe"],
            "tied to an original interruption",
        )
        jobs.append(job)
    cells = [(k, seeds.index(seed)) for k, seed in SPEC]
    binding = {
        "main_result": result,
        "implementation": records.file_hash(Path(__file__)),
        "plan": records.file_hash(SCOPE),
        "jobs": jobs,
        "unit": UNIT,
    }
    return base / "frames" / TASK, rows, scores, cells, binding


def study(root=plan.ROOT, dest=OUT, run=False):
    frames, rows, original, cells, binding = schedule(root)
    jobs = binding["jobs"]
    sample = dest / "sample.json"
    if run and not sample.exists():
        plan.history("test")
        check(os.sched_getaffinity(0) == set(plan.CPUS), "registered CPU set")
        dest.mkdir(parents=True, exist_ok=True)
        sources = evolution.materialize(rows)
        with logs.locked(dest):
            with (
                records.ActiveTimer(dest),
                ProcessPoolExecutor(
                    max_workers=plan.WORKERS,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=(TASK,),
                ) as pool,
            ):
                todo = [
                    pool.submit(observe, frames, job, sources[name])
                    for (name, _), job in zip(cells, jobs, strict=True)
                ]
                results = [f.result() for f in todo]
            logs.write(
                sample,
                {"inputs": binding, "timer": logs.read(dest / "timing.json"), "results": results},
            )
    saved = logs.read(sample)
    check(saved["inputs"] == binding, "fixed interruption study")
    outcomes = []
    for job, result in zip(jobs, saved["results"], strict=True):
        packet = {"binding": job, "result": result}
        measured = collect.inspect(packet, job, collect.reset(frames, job["seed"]))
        outcomes.append(measured["result"])
    summary, trials = sensitivity(rows, original, cells, outcomes)
    check(
        summary["original"] == logs.read(root / "choices.json")["choices"][UNIT],
        "do not replace the registered choice",
    )
    summary.update(
        sample=logs.digest(saved),
        steps=sum(len(t["episode"]["actions"]) for t in saved["results"]),
        timing=saved["timer"],
    )
    export.write(dest, "combinations", trials, run)
    export.write(dest, "summary", summary, run)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    print(study(args.root, args.out, args.run))


if __name__ == "__main__":
    main()
