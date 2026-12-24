"""Freeze a separate, balanced validation experiment on whole search archives."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from benchmarks import splits
from evaluator import sandbox
from evaluator.kits import KIT_COUNT, SHAPES, catalog
from experiments import records
from search import logs, population
from study import design, register, workflow

from . import rank_plan

ID = "archive-race-v1"
ROOT = design.PROJECT / "runs" / ID
PLAN = Path(__file__).parent / "race" / "plan.json"
SEED = 2026121504
PEG, KITS = design.PRIMARY
HALF = 20


def panels():
    """Only shape 16 needs a second board outside the original development set."""
    rng = random.Random(SEED)
    excluded = set(range(splits.DEVELOPMENT_END))
    forbidden = set()
    for data in (design.main_plan()["panels"], json.loads(splits.MANIFEST.read_text())["scenes"]):
        for task, assignments in data.items():
            for panel in assignments.values():
                excluded.update(panel)
                if task == KITS:
                    forbidden.update(splits.kit_for_seed(seed, KIT_COUNT) for seed in panel)
    seen = {splits.kit_for_seed(i, KIT_COUNT) for i in range(splits.DEVELOPMENT_END)}
    catalog_items = catalog()
    if seen & forbidden or len(SHAPES) != HALF:
        raise ValueError("Unexpected overlap or shape count")
    resets = {k: [] for k in design.PRIMARY}
    boards = []

    def new():
        seed = rng.randrange(splits.DEVELOPMENT_END, 2**31)
        if seed in excluded:
            return None
        excluded.add(seed)
        return seed

    while len(resets[PEG]) < 2 * HALF:
        seed = new()
        if seed is not None:
            resets[PEG].append(seed)
    for half in (0, 1):
        for shape in rng.sample(range(HALF), HALF):
            known = not (half == 1 and shape == 16)
            for _ in range(50000):
                seed = new()
                if seed is None:
                    continue
                board = splits.kit_for_seed(seed, KIT_COUNT)
                if (board in seen) != known or board in forbidden:
                    continue
                if int(catalog_items[board]["obj_to_place"]) != shape:
                    continue
                forbidden.add(board)
                resets[KITS].append(seed)
                boards.append(
                    {"seed": seed, "board": board, "shape": shape, "development_board": known}
                )
                break
            else:
                raise ValueError("No compatible board found")
    return resets, boards


def archive(job, rows):
    """Use status and public ranking alone. Do not read any original validation scores."""
    if len(rows) != job.slots or [v["slot"] for v in rows] != list(range(1, job.slots + 1)):
        raise ValueError("Proposal sequence changed")
    by_slot = {v["slot"]: v["policy"] for v in rows if v["status"] == "evaluated"}
    if not 2 <= len(by_slot) <= 10 or len(set(by_slot.values())) != len(by_slot):
        raise ValueError("Expected 2-10 distinct evaluated programs")
    checkpoints = []
    for end in design.CHECKPOINTS:
        best = population.archive(rows[:end], 1, rank_arrivals=job.task == PEG)
        if not best:
            raise ValueError("Missing either checkpoint leader")
        checkpoints.append(best[0])
    order = population.archive(rows, job.slots, rank_arrivals=job.task == PEG)
    ranking = list(dict.fromkeys([*reversed(checkpoints), *order, *by_slot]))
    return {
        "job": job.key,
        "task": job.task,
        "method": job.condition,
        "repetition": job.repetition,
        "checkpoints": checkpoints,
        "priority": [{"slot": s, "policy": by_slot[s]} for s in ranking],
    }


def derive(root=register.ROOT):
    layouts, boards = panels()
    groups = []
    distinct = {}
    for job in design.jobs(design.main_plan()):
        if job.task not in design.PRIMARY or job.condition not in rank_plan.METHODS:
            continue
        rows = [
            logs.read(logs.folder(root / "search" / job.key, i) / "decision.json")
            for i in range(1, job.slots + 1)
        ]
        group = archive(job, rows)
        groups.append(group)
        for row in group["priority"]:
            source = sandbox.load_source(workflow.program_path(root, job.key, row["slot"]))
            if sandbox.identifier(source) != row["policy"]:
                raise ValueError("Changed source")
            distinct.setdefault(
                (job.task, row["policy"]), {"task": job.task, "job": job.key, **row}
            )
    rng = random.Random(SEED + 1)
    schedule = []
    for task in design.PRIMARY:
        items = [v for v in distinct.values() if v["task"] == task]
        rng.shuffle(items)
        schedule.extend(items)
    coverage = Counter((g["task"], g["method"]) for g in groups)
    expected = {(task, method): 30 for task in design.PRIMARY for method in rank_plan.METHODS}
    episodes = sum(len(layouts[t["task"]]) for t in schedule)
    if coverage != expected or sum(len(g["priority"]) for g in groups) != 1000 or episodes != 34200:
        raise ValueError("Archive or evaluation budget changed")
    return {
        "study": ID,
        "scope": "post hoc development experiment",
        "seals": {stage: logs.read(root / stage / "seal.json") for stage in workflow.STAGES},
        "plan_sha256": records.file_hash(PLAN.with_name("README.md")),
        "code_sha256": records.file_hash(Path(__file__)),
        "analysis_sha256": records.file_hash(PLAN.parent.parent / "race_eval.py"),
        "seed": SEED,
        "panels": layouts,
        "boards": boards,
        "groups": groups,
        "schedule": schedule,
        "episodes": episodes,
        "max_requests": 0,
    }


def frozen():
    if logs.read(PLAN) != derive():
        raise ValueError("Development study changed")
    for path in (
        PLAN,
        PLAN.with_name("README.md"),
        Path(__file__).resolve(),
        PLAN.parent.parent / "race_eval.py",
    ):
        register.publication(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or ROOT.exists():
            raise ValueError("Use a single publication before collection")
        logs.write(PLAN, derive())
    else:
        frozen()
    data = logs.read(PLAN)
    print(
        len(data["groups"]),
        "archives,",
        len(data["schedule"]),
        "distinct programs,",
        data["episodes"],
        "assigned",
    )


if __name__ == "__main__":
    main()
