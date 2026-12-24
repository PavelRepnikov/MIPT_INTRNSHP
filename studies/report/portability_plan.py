"""Freeze the original feasible choices and a further, disjoint development panel."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from benchmarks import splits
from evaluator.kits import KIT_COUNT, SHAPES, catalog
from experiments import records
from search import logs
from study import design, register

from . import check_main, check_race, cue_plan, race_plan, rank_plan
from .check_main import require

ID = "selection-transfer-v1"
ROOT = design.PROJECT / "runs" / ID
HERE = Path(__file__).resolve().parent
PLAN = HERE / "portability" / "plan.json"
RACE = race_plan.PLAN.parent / "results"
REGISTERED = HERE / "results" / "registered"
MATERIALS = (
    PLAN.with_name("README.md"),
    HERE / "portability_plan.py",
    HERE / "portability_eval.py",
)
SEED = 2026121602
PEG, KITS = design.PRIMARY
SITES = 200
RULES = ("two", "race", "all")
SIDES = ("X", "Y")


def panels(race):
    """Sample boards uniformly within shape before assigning loose-piece resets."""
    excluded = set(range(splits.DEVELOPMENT_END))
    forbidden = set()
    for data in (design.main_plan()["panels"], json.loads(splits.MANIFEST.read_text())["scenes"]):
        for task, assignments in data.items():
            for panel in assignments.values():
                excluded.update(panel)
                if task == KITS:
                    forbidden.update(splits.kit_for_seed(seed, KIT_COUNT) for seed in panel)
    seen = {splits.kit_for_seed(s, KIT_COUNT) for s in range(splits.DEVELOPMENT_END)}
    for data in (race["panels"], logs.read(cue_plan.PLAN)["panels"]):
        for panel in data.values():
            excluded.update(panel)
    forbidden.update(splits.kit_for_seed(s, KIT_COUNT) for s in race["panels"][KITS])
    available = set(range(KIT_COUNT)) - forbidden - seen
    familiar = seen - forbidden
    require(len(available) == 273 and len(familiar) == 71, "development board inventory")
    shapes = [b["obj_to_place"] for b in catalog()]
    rng = random.Random(SEED)

    def fresh():
        while True:
            seed = rng.randrange(splits.DEVELOPMENT_END, 2**31)
            if seed not in excluded:
                excluded.add(seed)
                return seed

    peg = [fresh() for _ in range(SITES)]
    selected = {}
    for shape in range(len(SHAPES)):
        for panel in ("primary", "comparison"):
            old = panel == "comparison" and shape not in (11, 16)
            pool = familiar if old else available
            board = rng.choice(sorted(b for b in pool if shapes[b] == shape))
            pool.remove(board)
            selected[board] = {"shape": shape, "panel": panel, "development_board": old}
    remaining = [sum(shapes[b] == s for b in available) for s in range(len(SHAPES))]
    require(min(remaining) >= 7 and len(available) == 251, "reserve for future work")
    # Use the first five hits for each board in the same stream of IID reset draws.
    counts = Counter()
    boards = []
    for _ in range(50000):
        seed = fresh()
        board = splits.kit_for_seed(seed, KIT_COUNT)
        if board in selected and counts[board] < 5:
            boards.append({"seed": seed, "board": board, **selected[board]})
            counts[board] += 1
        if len(boards) == SITES:
            break
    require(counts == {b: 5 for b in selected} and len(boards) == SITES, "kit resets")
    rng.shuffle(boards)
    return {PEG: peg, KITS: [r["seed"] for r in boards]}, boards, remaining, rng


def fixed_choices(race, rows):
    """Exclude the hindsight maximum. The choice cannot depend on scores or order checks."""
    expected = {
        (g["job"], side, rule): g for g in race["groups"] for side in SIDES for rule in RULES
    }
    programs = {(g["job"], p["slot"]): p["policy"] for g in race["groups"] for p in g["priority"]}
    selected = []
    for row in rows:
        if row["rule"] == "maximum":
            continue
        key = row["job"], row["screen"], row["rule"]
        require(key in expected, "repeated or invalid choice")
        group = expected.pop(key)
        fields = ("job", "task", "repetition", "method")
        require(all(str(group[k]) == row[k] for k in fields), "choice identity")
        slot = int(row["slot"])
        require(programs.get((row["job"], slot)) == row["policy"], "selected program")
        selected.append(
            {
                **{k: group[k] for k in fields},
                "screen": row["screen"],
                "rule": row["rule"],
                "slot": slot,
                "policy": row["policy"],
            }
        )
    require(not expected, "missing choice")
    return selected


def derive():
    previous = check_race.verify(RACE, REGISTERED)
    race = logs.read(race_plan.PLAN)
    choices = fixed_choices(race, check_main.rows(RACE / "choices.csv"))
    layouts, boards, remaining, rng = panels(race)
    unique = {}
    for row in choices:
        unique.setdefault(
            (row["task"], row["policy"]), {k: row[k] for k in ("task", "job", "slot", "policy")}
        )
    schedule = []
    for task in design.PRIMARY:
        items = [v for v in unique.values() if v["task"] == task]
        rng.shuffle(items)
        schedule.extend(items)
    require(
        len(choices) == 720
        and Counter((r["task"], r["method"]) for r in choices)
        == {(t, m): 180 for t in design.PRIMARY for m in rank_plan.METHODS}
        and Counter(r["task"] for r in schedule) == {PEG: 52, KITS: 91},
        "transfer budget",
    )
    return {
        "study": ID,
        "scope": "post hoc development assessment of previously selected programs",
        "materials": {p.name: records.file_hash(p) for p in MATERIALS},
        "race": {
            "plan": logs.digest(race),
            "choices": records.file_hash(RACE / "choices.csv"),
            "summary": records.file_hash(RACE / "summary.json"),
            "seal": previous["usage"]["seal"],
        },
        "seals": race["seals"],
        "seed": SEED,
        "panels": layouts,
        "boards": boards,
        "remaining_by_shape": remaining,
        "choices": choices,
        "schedule": schedule,
        "episodes": len(schedule) * SITES,
        "max_requests": 0,
    }


def frozen():
    data = logs.read(PLAN)
    require(data == derive(), "fixed transfer comparison")
    commit = register.publication(PLAN)
    for path in (race_plan.PLAN, RACE / "choices.csv", RACE / "summary.json", *MATERIALS):
        revision = register.publication(path)
        # Both sets of winners and the written design must predate the final panel.
        if path not in MATERIALS[1:]:
            register.git("merge-base", "--is-ancestor", revision, commit + "^")
        else:
            register.git("merge-base", "--is-ancestor", revision, commit)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or ROOT.exists():
            raise ValueError("Publish once, before new assessment")
        for path in (PLAN.with_name("README.md"), RACE / "choices.csv", RACE / "summary.json"):
            register.publication(path)
        data = derive()
        logs.write(PLAN, data)
    else:
        data = frozen()
    print(
        len(data["choices"]),
        "choices,",
        len(data["schedule"]),
        "sources,",
        data["episodes"],
        "assigned,",
        sum(data["remaining_by_shape"]),
        "boards reserved",
    )


if __name__ == "__main__":
    main()
