"""Verify camera estimator usage on one matched example per accepted family."""

import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import recording, sandbox
from evaluator.rollout import Episode
from search import logs
from study import register

from . import collect, evolution, movies, probes, registry, sensors
from . import design as d
from .design import check

OUT = d.HERE / "readings.json"


def choose(family):
    trials = [v["train"] for v in family["versions"]]
    groups = list(zip(*trials, strict=True))
    for i, group in enumerate(groups):
        if len({r["result"] == "success" for r in group}) > 1:
            return i
    for i, group in enumerate(groups):
        if any(r["result"] not in sensors.FAULTS for r in group):
            return i
    return 0


def jobs(root, key):
    plan, _, prior = registry.context("test", history=False)
    rows = registry.history_for(root, "test", key, prior)
    sources = evolution.materialize(rows)
    for row in rows.values():
        if not row["versions"]:
            continue
        i = choose(row)
        seed = plan["layouts"][key]["train"][i]
        stage = "prefix" if row["arm"] == "prefix" else "fork"
        for v in row["versions"]:
            source = sources[v["name"]]
            path = collect.path_for(root / stage / key, v["policy"], seed)
            item = logs.read(path)
            check(item["binding"]["previous"] == prior[stage]["previous"], "sealed training trial")
            if item["result"] is None:
                continue
            result = item["result"]
            ep = result["episode"]
            check(sandbox.identifier(source) == result["policy"] == v["policy"], "measured policy")
            check(
                ep["seed"] == seed and ep["outcome"] == v["train"][i]["result"], "measured outcome"
            )
            yield (
                path,
                source,
                {
                    "task": key,
                    "id": v["name"],
                    "index": i,
                    "record": logs.digest(item),
                    "stage": stage,
                    "seed": seed,
                    "steps": len(ep["actions"]),
                    "outcome": ep["outcome"],
                },
            )


def measure(root, path, source, job):
    item = logs.read(path)
    check(job["record"] == logs.digest(item), "input unchanged")
    key = job["task"]
    stored = item["result"]
    with probes.worker(d.TASKS[key], source + movies.OBSERVE) as observer:
        env = movies.Instrumented(collect._env, root / "frames" / key, observer)
        ep = Episode(**stored["episode"])
        recording.replay(env, ep, stored["simulator"])
        readings = movies.measurements(observer.finish(ep.actions))
    result = {**job, **readings}
    logs.write(root / "measurements" / (job["id"] + ".json"), result)
    return result


def gather(root, key, workers=0):
    schedule = list(jobs(root, key))
    base = root / "measurements"
    if workers:
        base.mkdir(exist_ok=True, parents=True)
        todo = [p for p in schedule if not (base / (p[2]["id"] + ".json")).exists()]
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=collect.initialize,
                initargs=(key,),
            ) as pool:
                for start in range(0, len(todo), workers):
                    if (root / "PAUSE").exists():
                        raise collect.Paused("Camera measurement pause")
                    tasks = [
                        pool.submit(measure, root, *args) for args in todo[start : start + workers]
                    ]
                    for f in tasks:
                        value = f.result()
                        print(value["id"], value["status"], len(value["calls"]), flush=True)
    records = [logs.read(base / (job["id"] + ".json")) for _, _, job in schedule]
    verify(schedule, records)
    return records


def verify(schedule, records):
    for (_, _, job), row in zip(schedule, records, strict=True):
        check(all(row[k] == v for k, v in job.items()), "matched sample")
        check(row["status"] in {"matched", "unavailable", "diverged"}, "measurement status")
        check(not row["calls"] or row["status"] == "matched", "action agreement")
        for step, api, found in row["calls"]:
            check(
                0 <= step < row["steps"] and api in movies.APIS and type(found) is bool,
                "observed estimator",
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    digest = logs.digest(logs.read(d.RECEIPTS["test"]))
    if args.verify:
        data = logs.read(OUT)
        check(data["test"] == digest, "final results")
        records = data["cases"]
        for k in d.TASKS:
            verify(list(jobs(args.root, k)), records[k])
    else:
        check(not OUT.exists(), "new diagnostic")
        register.publication(d.RECEIPTS["test"])
        register.publication(d.HERE / "OBSERVATIONS.md")
        with logs.locked(args.root):
            records = {k: gather(args.root, k, args.workers) for k in d.TASKS}
        logs.write(OUT, {"test": digest, "cases": records})
    for key, cases in records.items():
        print(
            key,
            len(cases),
            "episodes",
            sum(r["status"] == "matched" for r in cases),
            "matched",
            sum(any(t > 0 for t, _, _ in r["calls"]) for r in cases),
            "later readings",
        )


if __name__ == "__main__":
    main()
