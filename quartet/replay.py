"""Independently replay the quartet study, preserving the original scores."""

import argparse
import os
import tempfile
from pathlib import Path

from collection import pool
from search import logs
from study import register, workflow
from wrist import repeat, reproduce

from . import protocol, runner

TARGET = protocol.HERE / "replay"


def binding(data):
    return {
        "collection": logs.digest(data["manifest"]),
        "stages": {stage: data["stages"][stage]["seal"] for stage in workflow.STAGES},
        "selection": logs.digest(data["selection"]),
    }


def guard(root, folder):
    if folder.resolve().is_relative_to(root.resolve()):
        raise ValueError("Keep the replay outside the sealed evidence")


def collect(data, root, cache, stage, workers):
    guard(root, cache)
    plan = data["manifest"]["identity"]["plan"]
    cache.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        receipt = cache / "source.json"
        if not receipt.exists():
            if any(p.name != ".lock" for p in cache.iterdir()):
                raise ValueError("Expected a new replay directory")
            logs.write(receipt, binding(data))
        if logs.read(receipt) != binding(data):
            raise ValueError("Different source journals")
        for name in (stage,) if stage else repeat.STAGES:
            repeat.collect(root, plan, cache, name, workers)


def coverage(data, summary):
    for stage in workflow.STAGES:
        expected = data["stages"][stage]["counts"].get("episodes", 0)
        if summary["stages"][stage]["comparisons"] != expected:
            raise ValueError("Incomplete comparison")
    if summary["calibration"]["all"]["episodes"] != summary["stages"]["search"]["comparisons"]:
        raise ValueError("Missing search observations")


def save(data, root, cache, out):
    guard(root, out)
    if out.exists():
        raise FileExistsError("Keep the published replication separate")
    plan = data["manifest"]["identity"]["plan"]
    out.parent.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache), tempfile.TemporaryDirectory(dir=out.parent) as temp:
        if logs.read(cache / "source.json") != binding(data):
            raise ValueError("Different source journals")
        folder = Path(temp) / "copy"
        summary = reproduce.derive(root, plan, folder / "evidence", folder / "results", cache=cache)
        coverage(data, summary)
        logs.write(folder / "source.json", binding(data))
        folder.rename(out)


def verify(data, root, out=TARGET):
    if logs.read(out / "source.json") != binding(data):
        raise ValueError("Wrong source journal seals")
    plan = data["manifest"]["identity"]["plan"]
    summary = reproduce.verify(root, plan, out)
    coverage(data, summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--out", type=Path, default=TARGET)
    actions = parser.add_subparsers(dest="action", required=True)
    run = actions.add_parser("collect")
    run.add_argument("cache", type=Path)
    run.add_argument("--workers", type=int, choices=range(1, pool.WIDTH + 1), default=pool.WIDTH)
    run.add_argument("--stage", choices=repeat.STAGES)
    pack = actions.add_parser("save")
    pack.add_argument("cache", type=Path)
    actions.add_parser("verify")
    args = parser.parse_args()
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    if (
        args.rehearsal is not None
        and args.action == "save"
        and args.out.resolve().is_relative_to(protocol.HERE)
    ):
        raise ValueError("Keep rehearsal outputs separate")
    root = args.rehearsal or protocol.ROOT
    data = runner.run("test", demo_root=args.rehearsal, audit=True)
    if args.action == "collect":
        if not args.rehearsal and register.machine() != data["manifest"]["machine"]:
            print("Replicating on a different machine. Retain any discrepancies.")
        collect(data, root, args.cache, args.stage, args.workers)
    elif args.action == "save":
        save(data, root, args.cache, args.out)
    else:
        verify(data, root, args.out)


if __name__ == "__main__":
    main()
