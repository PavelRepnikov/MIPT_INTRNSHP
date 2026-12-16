"""Reproduce the original search observations and independently rerun each distinct case.

Use after scoring and the two removal checks. Only the evaluator subprocess runs
the generated code. Read-only resets prohibit adding or changing reference data.
"""

import argparse
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from collection import pool
from evaluator import sandbox
from evaluator import simulator as sim
from report import peg_signal, repeatability
from report.replay import fingerprint
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design

from . import capture, protocol, runner

STAGES = ("observer", "search", "validation", "test")
PROTOCOL = protocol.HERE / "replication"
_worker = None


@dataclass(frozen=True)
class Case:
    stage: str
    task: str
    policy: str
    scene: int
    paths: tuple[Path, ...]
    program: Path
    camera: bool
    entry: bool

    def key(self):
        if self.stage == "observer":
            # Use the exact cache key of the registered independent reconstruction.
            return logs.digest(logs.read(self.paths[0]))
        return logs.digest([self.stage, self.task, self.policy, self.scene])


def catalogue(root, plan, stage):
    search = "search" if stage == "observer" else stage
    groups = repeatability.catalogue(root, plan, search)
    jobs = {j.key: j for j in design.jobs(plan)}
    result = {}
    for (_, task, policy, seed), paths in groups.items():
        relative = paths[0].relative_to(root / search)
        job = jobs[Path(*relative.parts[:3]).as_posix()]
        if search == "search":
            src = paths[0].parent / "program.py"
        else:
            panel = logs.read(root / search / job.key / "panel.json")
            if search == "validation":
                stop = int(paths[0].parent.name)
                panel = next(x for x in panel["curve"] if x["checkpoint"] == stop)
            src = logs.folder(root / "search" / job.key, panel["slot"]) / "program.py"
        for chunk in [(p,) for p in paths] if stage == "observer" else [tuple(paths)]:
            case = Case(
                stage,
                task,
                policy,
                seed,
                chunk,
                src,
                search == "search" and job.camera_clearance,
                search == "search" and job.placement_entry,
            )
            key = case.key()
            if key in result or task != sim.PEG:
                raise ValueError("Unexpected duplicate replay key or task")
            result[key] = case
    return result


def pack(first, fresh):
    """Use a lossless patch only when all physical and diagnostic fields match."""
    fields = {"original": logs.digest(first), "digest": logs.digest(fresh)}
    if fingerprint(first) != fingerprint(fresh):
        return {**fields, "record": fresh}
    return {
        **fields,
        "capture": fresh["capture"],
        "clock": {k: fresh["episode"][k] for k in ("elapsed_s", "policy_s")},
        "geometry_s": fresh.get("cost", {}).get("geometry_s"),
    }


def restore(first, item):
    if logs.digest(first) != item["original"]:
        raise ValueError("Different original episode")
    if "record" in item:
        result = item["record"]
    else:
        if set(item["clock"]) != {"elapsed_s", "policy_s"}:
            raise ValueError("Unexpected clock fields")
        result = {
            **first,
            "capture": item["capture"],
            "episode": {**first["episode"], **item["clock"]},
        }
        if "cost" in first:
            result["cost"] = {**first["cost"], "geometry_s": item["geometry_s"]}
    if logs.digest(result) != item["digest"] or pack(first, result) != item:
        raise ValueError("Different reconstructed execution")
    return result


def initialize(root, stage):
    global _worker
    if _worker is not None:
        raise RuntimeError("Stage boundary requires a new process")
    if stage == "search":
        capture._install()
    base = root / ("search" if stage == "observer" else stage) / sim.PEG
    wrapper = peg_signal.Replay if stage == "observer" else MatchedStarts
    _worker = wrapper(sim.make_env(sim.PEG, False), base, replay=True)


def execute(case, key, out):
    if out.exists():
        return "existing"
    first = logs.read(case.paths[0])
    if first["episode"]["seed"] != case.scene or first["policy"] != case.policy:
        raise ValueError("Unexpected replay pairing")
    if case.stage == "observer":
        # Reconstruct a trajectory, with no candidate worker or new choice of action.
        result = _worker.run(case.paths[0], first)
        logs.write(out, {"record": key, "sample": result})
    else:
        source = sandbox.load_source(case.program)
        if sandbox.identifier(source) != case.policy:
            raise ValueError("Unexpected policy")
        # A terminated process leaves a durable charged gap. Do not retry its case.
        logs.write(out, {"pending": key})
        fresh = evaluation.evaluate(
            _worker,
            source,
            case.scene,
            diagnose=case.stage == "search",
            camera=case.camera,
            entry=case.entry,
        )
        if case.stage == "search":
            capture.verify_entry(fresh)
        packet = pack(first, fresh)
        restore(first, packet)
        logs.write(out, packet)
    return "new"


def collect(root, plan, cache, stage, workers):
    folder = cache / stage
    folder.mkdir(exist_ok=True, parents=True)
    cases = catalogue(root, plan, stage)
    extra = {p.stem for p in folder.glob("*.json")} - cases.keys()
    if extra:
        raise ValueError("Unexpected cached keys")
    tasks = [
        (case, k, folder / f"{k}.json")
        for k, case in cases.items()
        if not (folder / f"{k}.json").exists()
    ]
    print(stage, len(cases), "cases", len(tasks), "remaining", flush=True)
    if not tasks:
        return
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=mp.get_context("spawn"),
        initializer=initialize,
        initargs=(root, stage),
    ) as executor:
        width = 8 * workers
        # A host error stops submission. Never dispatch the same uncertain evaluation twice.
        for start in range(0, len(tasks), width):
            batch = tasks[start : start + width]
            futures = [executor.submit(execute, *args) for args in batch]
            for f in futures:
                f.result()
            print(stage, start + len(batch), "of", len(tasks), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--workers", type=int, default=pool.WIDTH, choices=range(1, pool.WIDTH + 1))
    args = parser.parse_args()
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    root = args.rehearsal or protocol.ROOT
    if args.rehearsal is None:
        from . import census, probe

        protocol.verify(runtime=True)
        for directory in (probe.ROOT, census.ROOT):
            logs.read(directory / "development" / "seal.json")
    data = runner.run("test", demo_root=args.rehearsal, audit=True)
    plan = data["manifest"]["identity"]["plan"]
    if args.cache.resolve().is_relative_to(root.resolve()):
        raise ValueError("Keep the cache outside the sealed evidence")
    args.cache.mkdir(exist_ok=True, parents=True)
    with logs.locked(args.cache):
        for stage in (args.stage,) if args.stage else STAGES:
            collect(root, plan, args.cache, stage, args.workers)


if __name__ == "__main__":
    main()
