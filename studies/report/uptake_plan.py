"""Identify the complete peg archive and freeze interventions before new layout scoring."""

import argparse
import random
from collections import Counter
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs
from study import design, register

from . import race_plan, refit_plan
from .check_main import require

TASK = refit_plan.TASK
ID = "peg-uptake-v1"
ROOT = design.PROJECT / "runs" / ID
PLAN = Path(__file__).parent / "uptake" / "plan.json"
SEED = 2026121507
MATERIALS = (
    Path(__file__).resolve(),
    PLAN.with_name("README.md"),
    PLAN.parent.parent / "uptake_eval.py",
)


def origin(method, slot, allowed, before, now):
    if allowed == "place":
        return {
            (True, True): "retained",
            (False, True): "introduced",
            (True, False): "removed",
            (False, False): "absent",
        }[before, now]
    if allowed:
        require(before == now, "locked place body")
        return "other_edit"
    if slot <= 3:
        return "founder"
    return "fresh" if method == "fresh" else "initialization_repair"


def archive(root, group, choice):
    key, side = group["job"], group["method"]
    slots = {}
    for item in sorted(group["priority"], key=lambda x: x["slot"]):
        slot = item["slot"]
        row, source = refit_plan.read(root, key, slot)
        require(item["policy"] == row["policy"], "validation source")
        anchors = row.get("edit") or {}
        allowed = anchors.get("allowed")
        parent = anchors.get("anchor")
        before = slots[parent]["direct"] if parent else False
        direct = any(name == "track_peg" for _, _, name in refit_plan.calls(source))
        hidden = (
            sandbox.identifier(refit_plan.variants(source)["hide_peg"])
            if direct
            else item["policy"]
        )
        require(direct == (hidden != item["policy"]), "mask identity")
        slots[slot] = {
            "job": key,
            "method": side,
            "repetition": group["repetition"],
            **item,
            "mask": hidden,
            "direct": direct,
            "anchor": parent,
            "allowed": allowed,
            "origin": origin(side, slot, allowed, before, direct),
            "selected": choice["slot"] == slot,
        }
    require(slots[choice["slot"]]["policy"] == choice["policy"], "selected program")
    return list(slots.values())


def derive(root=register.ROOT):
    race = logs.read(race_plan.PLAN)
    selection = logs.read(register.SELECTION)["programs"]
    proposals = []
    schedule = {}
    for group in race["groups"]:
        if group["task"] != TASK:
            continue
        for row in archive(root, group, selection[group["job"]]):
            proposals.append(row)
            if row["direct"]:
                schedule.setdefault(
                    row["mask"],
                    {
                        "job": row["job"],
                        "slot": row["slot"],
                        "source_slot": row["slot"],
                        "original": row["policy"],
                        "policy": row["mask"],
                        "condition": "hide_peg",
                    },
                )
    scenes = race["panels"][TASK]
    assignments = list(schedule.values())
    random.Random(SEED).shuffle(assignments)
    originals = {p["policy"] for p in proposals}
    require(
        len(scenes) == len(set(scenes)) == 40
        and len(assignments) == 108
        and len(originals) == 427
        and originals.isdisjoint(schedule)
        and len({p["original"] for p in assignments}) == len(assignments)
        and sum(p["selected"] for p in proposals) == 60
        and Counter(p["method"] for p in proposals) == {"phase": 260, "fresh": 242}
        and Counter(p["method"] for p in proposals if p["direct"]) == {"phase": 84, "fresh": 30},
        "complete archive and unique transformations",
    )
    return {
        "study": ID,
        "scope": "post hoc measurement extension",
        "materials": {path.name: records.file_hash(path) for path in MATERIALS},
        "validation_plan": logs.digest(race),
        "selection": logs.digest(selection),
        "panels": {TASK: scenes},
        "seed": SEED,
        "proposals": proposals,
        "schedule": assignments,
        "episodes": len(scenes) * len(assignments),
        "max_requests": 0,
    }


def frozen():
    race_plan.frozen()
    plan = logs.read(PLAN)
    require(derive() == plan, "held-peg archive plan")
    for p in (PLAN, *MATERIALS):
        register.publication(p)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or ROOT.exists() or race_plan.ROOT.exists():
            raise ValueError("Publish before validation layouts")
        plan = derive()
        logs.write(PLAN, plan)
    else:
        plan = frozen()
    print(
        len(plan["proposals"]),
        "proposals,",
        len(plan["schedule"]),
        "masked programs,",
        plan["episodes"],
        "new runs",
    )


if __name__ == "__main__":
    main()
