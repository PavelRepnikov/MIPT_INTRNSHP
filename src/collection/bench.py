"""Reproduce the throughput and equivalence checks on the offline rehearsal."""

import argparse
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from report.replay import fingerprint
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design, rehearsal

from .pool import WIDTH

_env = None


def development(root):
    if logs.read(root / "manifest.json")["identity"]["plan"] != rehearsal.plan():
        raise ValueError("This check uses the development rehearsal only")


def _trial(root, task, repeat):
    global _env
    if _env is None or _env.spec.id != task:
        if _env:
            _env.close()
        _env = MatchedStarts(sim.make_env(task, False), root / "test" / task, replay=True)
    job = next((root / "test" / task).glob("*/phase"))
    spec = logs.read(job / "panel.json")
    original = logs.folder(root / "search" / job.relative_to(root / "test"), spec["slot"])
    source = sandbox.load_source(original / "program.py")
    seed = spec["trials"][0]["scene"]
    expected = fingerprint(logs.read(job / f"{seed}.json"))
    for _ in range(repeat):
        if fingerprint(evaluation.evaluate(_env, source, seed)) != expected:
            raise ValueError(f"{task} trajectory changed")
    return repeat


def measure(root):
    development(root)
    with ProcessPoolExecutor(WIDTH, mp_context=get_context("spawn")) as workers:
        for task in design.TASKS:
            for count in (WIDTH, 1, WIDTH // 2, WIDTH):
                repeat = 1 if task == sim.TOOLHANG else 3
                start = time.perf_counter()
                n = sum(workers.map(_trial, [root] * count, [task] * count, [repeat] * count))
                duration = time.perf_counter() - start
                print(task, count, n, round(duration, 3), round(duration / n, 4), flush=True)


def compare(serial, concurrent):
    """Ignore timing, journal digests derived from timing and raw RGB rounding."""
    for root in (serial, concurrent):
        development(root)

    def files(root):
        return {
            p.relative_to(root)
            for p in root.rglob("*")
            if p.is_file() and "dispatch" not in p.relative_to(root).parts
        }

    if files(serial) != files(concurrent):
        raise ValueError("Different rehearsal file sets")
    counts = Counter()
    for path in sorted(files(serial)):
        a, b = serial / path, concurrent / path
        if (
            path.name in {"response.json", "request.json", "program.py", "panel.json"}
            or path.suffix == ".bin"
        ):
            if a.read_bytes() != b.read_bytes():
                raise ValueError(f"Different {path}")
            counts[path.name if path.suffix != ".bin" else "starts"] += 1
        elif path.suffix == ".json" and path.stem.isdigit():
            episode = logs.read(b)
            if fingerprint(logs.read(a)) != fingerprint(episode):
                raise ValueError(f"Trajectory changed in {path}")
            counts["episodes"] += 1
            counts["actions"] += len(episode["episode"]["actions"])
            counts["states"] += len(episode["episode"]["state_hashes"])
        elif path.name == "decision.json":
            x, y = logs.read(a), logs.read(b)
            for k in (
                "slot",
                "origin",
                "shared_from",
                "model",
                "operation",
                "parent",
                "status",
                "policy",
                "successes",
                "simulator_calls",
                "recovered",
                "lost",
                "behavior",
                "edit",
                "usage",
                "changed",
            ):
                if x.get(k) != y.get(k):
                    raise ValueError(f"Changed {k} in {path}")
            counts["decisions"] += 1
    if (
        logs.read(serial / "selection.json")["programs"]
        != logs.read(concurrent / "selection.json")["programs"]
    ):
        raise ValueError("Selection changed")
    if (counts["episodes"], counts["actions"], counts["states"]) != (249, 94507, 94756):
        raise ValueError("Incomplete rehearsal")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("serial", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    if args.compare:
        print(compare(args.serial, args.compare))
    else:
        measure(args.serial)


if __name__ == "__main__":
    main()
