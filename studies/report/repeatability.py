"""Measure repeated executions without giving any trial new credit."""

import argparse
import json
import lzma
import random
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from itertools import combinations
from pathlib import Path

from collection import amendment
from evaluator import sandbox
from evaluator import simulator as sim
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design, register, workflow

from . import diagnostics
from .replay import fingerprint

SAMPLE_SEED = 2026121501


def compare(x, y):
    """Report a discrepancy without rewriting or discarding either execution."""
    if fingerprint(x) == fingerprint(y):
        return "exact"
    try:
        if amendment.compare(x, y):
            return "runtime"
    except ValueError:
        pass
    return "unexplained"


def status(rows):
    if rows["unexplained"]:
        return "unexplained"
    return "runtime" if rows["runtime"] else "exact"


def repeated(key, records):
    """Compare every pair within a single (stage, task, policy, scene) group."""
    if len(records) < 2:
        raise ValueError("A repeat requires multiple executions")
    _, task, policy, scene = key
    base = dict(zip(("stage", "task", "policy", "scene"), key, strict=True))
    for item in records.values():
        ep = item["episode"]
        if (ep["task"], item["policy"], ep["seed"]) != (task, policy, scene):
            raise ValueError("Wrong task, policy or layout")
    ids = {k: fingerprint(r) for k, r in records.items()}
    pairs = Counter()
    errors = []
    for a, b in combinations(records, 2):
        x, y = records[a], records[b]
        if ids[a] == ids[b]:
            pairs["exact"] += 1
            continue
        outcome = compare(x, y)
        pairs[outcome] += 1
        errors.append(
            {
                **base,
                "kind": outcome,
                "first": a,
                "second": b,
                "first_steps": len(x["episode"]["actions"]),
                "second_steps": len(y["episode"]["actions"]),
                "first_outcome": x["episode"]["outcome"],
                "second_outcome": y["episode"]["outcome"],
                "native_changed": x["success"] != y["success"],
            }
        )
    native = sum(r["success"] for r in records.values())
    return {
        **base,
        "runs": len(records),
        "distinct_fingerprints": len(set(ids.values())),
        "classification": status(pairs),
        "native_wins": native,
        "mixed_success": 0 < native < len(records),
        "pairs": sum(pairs.values()),
        "runtime_pairs": pairs["runtime"],
        "unexplained_pairs": pairs["unexplained"],
    }, errors


def catalogue(root, plan, stage):
    groups = defaultdict(list)
    for job in design.jobs(plan):
        base = root / stage / job.key
        if stage == "search":
            for slot in range(1, job.slots + 1):
                path = logs.folder(base, slot)
                d = logs.read(path / "decision.json")
                for t in d["trials"]:
                    seed = t["seed"]
                    groups[(stage, job.task, d["policy"], seed)].append(path / f"{seed}.json")
        else:
            d = logs.read(base / "panel.json")
            for p in d["curve"] if stage == "validation" else [d]:
                path = base / str(p["checkpoint"]) if stage == "validation" else base
                for r in p["trials"]:
                    if r["outcome"] not in ("empty", "interrupted"):
                        seed = r["scene"]
                        groups[(stage, job.task, p["policy"], seed)].append(path / f"{seed}.json")
    return groups


def overlaps(root, plan, summary, target):
    """Use all scored duplicates including repeated validation checkpoints."""
    groups = []
    differences = []
    totals = {}
    for stage in workflow.STAGES:
        cat = catalogue(root, plan, stage)
        n = sum(map(len, cat.values()))
        if n != summary["stages"][stage]["counts"]["episodes"]:
            raise ValueError("Unaccounted execution in repeatability check")
        for key, paths in cat.items():
            if len(paths) < 2:
                continue
            if len(set(paths)) != len(paths):
                raise ValueError("Duplicate record path")
            row, errors = repeated(
                key, {p.relative_to(root).as_posix(): logs.read(p) for p in paths}
            )
            groups.append(row)
            differences.extend(errors)
        rows = [r for r in groups if r["stage"] == stage]
        totals[stage] = {
            "episodes": n,
            "distinct_program_layouts": len(cat),
            "repeated_groups": len(rows),
            "repeated_executions": sum(r["runs"] for r in rows),
            "classification": dict(Counter(r["classification"] for r in rows)),
            "mixed_native_groups": sum(r["mixed_success"] for r in rows),
            "within_group_pairs": sum(r["pairs"] for r in rows),
            "different_pairs": sum(r["stage"] == stage for r in differences),
        }
        print(stage, totals[stage], flush=True)
    target.mkdir(parents=True)
    diagnostics._json(target / "summary.json", totals)
    if groups:
        diagnostics._csv(target / "groups.csv", groups)
    if differences:
        diagnostics._csv(target / "different_pairs.csv", differences)


def sample(plan):
    """Use one prechosen layout per matched repetition, including empty or lost cells."""
    rng = random.Random(SAMPLE_SEED)
    by_task = {t: list(plan["panels"][t]["test"]) for t in design.TASKS}
    for task in design.TASKS:
        rng.shuffle(by_task[task])
    for job in design.jobs(plan):
        yield job, by_task[job.task][job.repetition - 1]


def serial(root, plan, target, *, save):
    """Check selected programs one worker at a time, retaining the actual new traces."""
    archive = target / "traces.json.xz"
    if save:
        target.mkdir(parents=True)
        measured = {}
    else:
        with lzma.open(archive, "rt") as source:
            measured = json.load(source)
    rows = []
    used = set()
    for task in design.TASKS:
        with ExitStack() as stack:
            env = None
            for job, seed in sample(plan):
                if job.task != task:
                    continue
                folder = root / "test" / job.key
                panel = logs.read(folder / "panel.json")
                original = next(r for r in panel["trials"] if r["scene"] == seed)
                info = {
                    "job": job.key,
                    "task": task,
                    "slot": panel["slot"],
                    "policy": panel["policy"],
                    "scene": seed,
                    "outcome": original["outcome"],
                    "steps": original["steps"],
                }
                row = {
                    **info,
                    "replay_outcome": None,
                    "replay_steps": None,
                    "classification": "absent",
                    "native_changed": None,
                }
                if original["outcome"] not in ("empty", "interrupted"):
                    source = sandbox.load_source(
                        workflow.program_path(root, job.key, panel["slot"])
                    )
                    if sandbox.identifier(source) != panel["policy"]:
                        raise ValueError("Different selected source")
                    stored = logs.read(folder / f"{seed}.json")
                    if save:
                        if env is None:
                            raw = stack.enter_context(closing(sim.make_env(task, False)))
                            env = MatchedStarts(raw, root / "test" / task, replay=True)
                        measured[job.key] = evaluation.evaluate(env, source, seed)
                    other = measured[job.key]
                    if other["policy"] != panel["policy"] or other["episode"]["seed"] != seed:
                        raise ValueError("Unexpected replay input")
                    used.add(job.key)
                    row.update(
                        replay_outcome=other["episode"]["outcome"],
                        replay_steps=len(other["episode"]["actions"]),
                        classification=compare(stored, other),
                        native_changed=other["success"] != stored["success"],
                    )
                rows.append(row)
                if save and len(rows) % 10 == 0:
                    print(
                        f"Checked {len(rows)}/{plan['budget']['searches']} selections", flush=True
                    )
    if set(measured) != used or len(rows) != plan["budget"]["searches"]:
        raise ValueError("Extra or missing replay records")
    if save:
        with lzma.open(archive, "xt", preset=3) as stream:
            json.dump(measured, stream, separators=(",", ":"), allow_nan=False)
        diagnostics._csv(target / "summary.csv", rows)
    else:
        from .check_main import rows as read_csv

        expected = [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]
        if expected != read_csv(target / "summary.csv"):
            raise ValueError("Serial replay summary changed")
    print(dict(Counter(r["classification"] for r in rows)))
    print("Different native results", sum(r["native_changed"] is True for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("overlap", "serial", "verify"))
    parser.add_argument("target", type=Path)
    parser.add_argument("--registered", type=Path, required=True)
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    root = args.rehearsal or register.ROOT
    identity = logs.read(root / "manifest.json")["identity"]
    summary = json.loads((args.registered / "summary.json").read_text())
    if summary["study"] != identity["id"] or any(
        logs.read(root / name / "seal.json") != summary["stages"][name]["seal"]
        for name in workflow.STAGES
    ):
        raise ValueError("Require the original seals and statistical release")
    if args.action == "overlap":
        overlaps(root, identity["plan"], summary, args.target)
    else:
        serial(root, identity["plan"], args.target, save=args.action == "serial")


if __name__ == "__main__":
    main()
