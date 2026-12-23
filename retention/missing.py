"""Post-training investigation of a matrix access failure in case two, via passive playback."""

import argparse
import multiprocessing
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from discovery import closed_loop, collect, evolution, movies, probes
from discovery.design import TASKS, check
from evaluator import recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from search import logs

from . import dataset, export, plan

OUT = plan.HERE / "missing"
SCOPE = plan.HERE / "MISSING_RU.md"

# Observe only model-owned variables and the public sensor helper. The robot is driven by
# the already recorded command stream, even if the secondary process fails or diverges.
OBSERVE = b"""
_retention_api=robot
_retention_view=[0]
class _Read:
    def __getattr__(self,key):
        return getattr(_retention_api,key)
    def landmarks(self,*a,**kw):
        report=_retention_api.landmarks(*a,**kw)
        _retention_view[0]=1 if report is None else 2 if report.get("target") is None else 3
        return report
robot=_Read()
__old=act
__phases=("detect","grasp","close","lift","align","insert","release","retreat","done")
def __state():
    phase=mem.get("phase","detect")
    return __phases.index(phase) if phase in __phases else -1
def act(obs):
    before=__state()
    _retention_view[0]=0
    answer=__old(obs)
    trace(254,before,__state(),int(mem.get("peg") is not None),
          int(mem.get("hole") is not None),_retention_view[0])
    return answer
"""


def schedule(root):
    jobs = []
    for repeat in (1, 2):
        unit = plan.name(2, repeat)
        base = root / unit
        rows = logs.read(base / "fork/peg/seal.json")["data"]["rows"]
        parent = next(
            r["versions"][0]["name"] for r in rows.values() if r.get("archive") == "recent"
        )
        variants = dataset.versions(rows)
        sources = evolution.materialize(rows)
        for stage in ("fork", "validation"):
            seeds = dataset.units()[unit]["panels"][stage]
            for i, seed in enumerate(seeds, 1):
                for name in (parent, "C.0", "E.0", "G.0"):
                    _, v = variants[name]
                    packet = logs.read(collect.path_for(base / stage / "peg", v["policy"], seed))
                    item = packet["result"]
                    check(item is not None, "complete case-two sample")
                    ep = item["episode"]
                    check(TASKS["peg"] == ep["task"] and seed == ep["seed"], "same peg layout")
                    trial = {
                        "unit": unit,
                        "task": "peg",
                        "repeat": repeat,
                        "stage": stage,
                        "index": i,
                        "seed": seed,
                        "version": name,
                        "policy": v["policy"],
                        "record": logs.digest(packet),
                        "outcome": ep["outcome"],
                        "steps": len(ep["actions"]),
                        "type_error": int(item["fault"].get("exception") == "TypeError"),
                        "line": item["fault"].get("line"),
                        "lift": int("lifted" in ep["milestones"]),
                        "next": int("entered" in ep["milestones"]),
                        "success": int(item["success"]),
                    }
                    jobs.append((trial, sources[name]))
    check(len(jobs) == 176, "two studies of 22 scenes and 4 programs")
    return jobs


def probe(root, job, source):
    check(sandbox.identifier(source) == job["policy"], "original program")
    base = root / job["unit"]
    item = closed_loop.original(base, job)
    ep = Episode(**item["episode"])
    with probes.worker(ep.task, source + OBSERVE) as observer:
        env = movies.Instrumented(collect._env, base / "frames" / job["task"], observer)
        recording.replay(env, ep, item["simulator"])
        signal = observer.finish(ep.actions)
    return {"record": job["record"], "signal": signal}


def extract(job, observation):
    check(observation["record"] == job["record"], "original episode")
    log = observation["signal"]
    check(log["status"] in ("matched", "diverged", "unavailable"), "observer status")
    events = log["events"]
    keys = (
        "waiting",
        "end_no_hole",
        "redetect",
        "recovered",
        "insert",
        "camera_count",
        "target_seen",
        "missing_target",
        "first_target",
    )
    if log["status"] != "matched":
        check(not events, "drop unmatched readings")
        return {"observer": log["status"], **dict.fromkeys(keys)}
    check(len(events) == job["steps"], "complete observations")
    for step, (i, tag, before, after, peg, hole, report, end) in enumerate(events):
        check(
            (step, 254, 0) == (i, tag, end)
            and before in range(-1, 9)
            and after in range(-1, 9)
            and peg in (0, 1)
            and hole in (0, 1)
            and report in range(4),
            "known states",
        )
    retry = next((i for i, e in enumerate(events) if e[2:4] == [4, 0]), None)
    detect = [i for i, e in enumerate(events) if e[6] == 3]
    return {
        "observer": log["status"],
        "waiting": int(len(events) == 100 and all(e[2] == e[3] == 0 for e in events)),
        "end_no_hole": int(bool(events and events[-1][3] == 4 and events[-1][5] == 0)),
        "redetect": int(retry is not None),
        "recovered": int(retry is not None and any(e[5] == 1 for e in events[retry + 1 :])),
        "insert": int(any(e[2] == 5 for e in events)),
        "camera_count": sum(e[6] != 0 for e in events),
        "target_seen": int(bool(detect)),
        "missing_target": int(any(e[6] == 2 for e in events)),
        "first_target": detect[0] if detect else None,
    }


def aggregate(rows):
    failures = {(r["stage"], r["seed"]) for r in rows if r["version"] == "C.0" and r["type_error"]}
    groups = defaultdict(list)
    for r in rows:
        key = r["repeat"], r["stage"], r["version"]
        groups[*key, "all"].append(r)
        if (r["stage"], r["seed"]) in failures:
            groups[*key, "failed_C"].append(r)
    for (repeat, stage, name, what), items in groups.items():
        fields = (
            "type_error",
            "waiting",
            "end_no_hole",
            "redetect",
            "recovered",
            "insert",
            "target_seen",
            "missing_target",
            "lift",
            "next",
            "success",
        )
        yield {
            "repeat": repeat,
            "stage": stage,
            "version": name,
            "scenes": what,
            "n": len(items),
            "matched": sum(t["observer"] == "matched" for t in items),
            **{k: sum(r[k] or 0 for r in items) for k in fields},
        }


def study(root=plan.ROOT, dest=OUT, run=False):
    decision = dataset.chain(root, "validation")
    jobs = schedule(root)
    meta = {
        "selection": decision,
        "scope": records.file_hash(SCOPE),
        "observer": records.file_hash(Path(__file__)),
        "jobs": logs.digest([j for j, _ in jobs]),
    }
    path = dest / "sample.json"
    if run and not path.exists():
        plan.history("validation")
        dest.mkdir(exist_ok=True, parents=True)
        with logs.locked(dest):
            with (
                records.ActiveTimer(dest) as timer,
                ProcessPoolExecutor(
                    max_workers=plan.WORKERS,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=("peg",),
                ) as pool,
            ):
                tasks = [pool.submit(probe, root, t, s) for t, s in jobs]
                results = []
                for i, future in enumerate(tasks, 1):
                    results.append(future.result())
                    if i % 20 == 0:
                        print("case 2", i, flush=True)
                        timer.checkpoint()
            logs.write(
                path,
                {"inputs": meta, "observations": results, "timer": logs.read(dest / "timing.json")},
            )
    data = logs.read(path)
    check(data["inputs"] == meta, "registered subset")
    trials = [
        {**job, **extract(job, signal)}
        for (job, _), signal in zip(jobs, data["observations"], strict=True)
    ]
    summary = list(aggregate(trials))
    export.write(dest, "episodes", trials, run)
    export.write(dest, "counts", summary, run)
    return trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    trials = study(args.root, args.out, args.run)
    print("Matched", sum(r["observer"] == "matched" for r in trials), "/", len(trials))
    print("TypeError", sum(r["type_error"] for r in trials))


if __name__ == "__main__":
    main()
