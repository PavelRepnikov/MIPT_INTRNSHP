"""Recheck each screening decision with an independent tabulation of native wins."""

import argparse
import json
from pathlib import Path

from search import logs
from study import design

from . import check_main, race_eval, race_plan
from .check_main import require


def allocation(group, rule, screening, assessment):
    """Use ordered integer vectors. The assessment vector is used only for the maximum."""
    slots = [p["slot"] for p in group["priority"]]
    k = len(slots)
    require(2 <= k <= 10 and len(set(slots)) == k, "archive size")
    require(
        slots[: len(set(group["checkpoints"]))]
        == list(dict.fromkeys(reversed(group["checkpoints"]))),
        "checkpoint tie order",
    )
    if rule == "maximum":
        best = max(map(sum, assessment))
        return slots[next(i for i, v in enumerate(assessment) if sum(v) == best)], 0, []
    active = list(range(k))
    plan = []
    totals = [0] * k
    if rule == "two":
        active = [slots.index(s) for s in group["checkpoints"]]
        rounds = [(0, 20)]
    elif rule == "race":
        rounds = [(0, 4), (4, (40 - 4 * k) // 2 + 4)]
    elif rule == "all":
        rounds = [(0, 20)]
    else:
        raise ValueError("Invalid rule")
    for start, end in rounds:
        if start:
            active = sorted(active, key=lambda i: (-totals[i], i))[:2]
        for i in active:
            hits = sum(screening[i][start:end])
            totals[i] += hits
            plan.append({"slot": slots[i], "start": start, "end": end, "wins": hits})
    chosen = min(active, key=lambda i: (-totals[i], i))
    return slots[chosen], 20 * k if rule == "all" else 40, plan


def decisions(plan, trials, choices):
    by_key = {(t["task"], t["policy"], t["scene"]): t["outcome"] == "success" for t in trials}
    require(len(by_key) == len(trials), "duplicate execution")
    by_choice = {(r["job"], r["screen"], r["rule"]): r for r in choices}
    require(
        len(by_choice) == len(choices) == 8 * len(plan["groups"]), "missing or duplicate decision"
    )
    for group in plan["groups"]:
        task = group["task"]
        reset = plan["panels"][task]
        panel = [[by_key[task, p["policy"], s] for s in reset] for p in group["priority"]]
        slots = [p["slot"] for p in group["priority"]]
        for side in ("X", "Y"):
            screen = [r[:20] if side == "X" else r[20:] for r in panel]
            assess = [r[20:] if side == "X" else r[:20] for r in panel]
            control = None
            for rule in ("two", "race", "all", "maximum"):
                entry = by_choice[group["job"], side, rule]
                slot, cost, ledger = allocation(
                    group, rule, screen, assess if rule == "maximum" else None
                )
                score = assess[slots.index(slot)]
                if rule == "two":
                    control = score
                require(
                    int(entry["slot"]) == slot
                    and int(entry["cost"]) == cost
                    and json.loads(entry["allocations"]) == ledger
                    and int(entry["assessment"]) == sum(score)
                    and int(entry["two"]) == sum(control)
                    and int(entry["gain"])
                    == sum(x > y for x, y in zip(score, control, strict=True))
                    and int(entry["loss"])
                    == sum(x < y for x, y in zip(score, control, strict=True)),
                    f"choice or screen budget changed for {group['job']}/{side}/{rule}",
                )


def verify(directory, registered):
    plan = logs.read(race_plan.PLAN)
    summary = json.loads((directory / "summary.json").read_text())
    main = json.loads((registered / "summary.json").read_text())
    require(
        all(v == main["stages"][stage]["seal"] for stage, v in plan["seals"].items()), "main seal"
    )
    proposals = {
        (r["job"], r["slot"]): r["policy"]
        for r in check_main.rows(registered / "proposals.csv")
        if r["status"] == "evaluated"
        and r["task"] in design.PRIMARY
        and r["method"] in ("phase", "fresh")
    }
    require(
        proposals
        == {(g["job"], str(p["slot"])): p["policy"] for g in plan["groups"] for p in g["priority"]},
        "archive membership",
    )
    leaders = {
        (r["job"], r["checkpoint"]): r["slot"] for r in check_main.rows(registered / "curves.csv")
    }
    require(
        all(
            [int(leaders[g["job"], c]) for c in ("5", "10")] == g["checkpoints"]
            for g in plan["groups"]
        ),
        "checkpoint leaders",
    )
    trials = check_main.rows(directory / "trials.csv")
    for x in trials:
        x["scene"] = int(x["scene"])
    expected = [
        (item["task"], item["job"], str(item["slot"]), item["policy"], scene)
        for item in plan["schedule"]
        for scene in plan["panels"][item["task"]]
    ]
    require(
        expected == [(x["task"], x["job"], x["slot"], x["policy"], x["scene"]) for x in trials],
        "assignment order",
    )
    usage = summary["usage"]
    require(
        summary["study"] == plan["study"]
        and usage["episodes"] == len(trials)
        and not usage["requests"]
        and usage["counts"]["native"] == sum(t["outcome"] == "success" for t in trials)
        and usage["counts"]["actions"] == sum(int(t["steps"]) for t in trials)
        and usage["counts"].get("lost_attempts", 0)
        == sum(t["outcome"] == "interrupted" for t in trials),
        "archive budget",
    )
    decisions(plan, trials, check_main.rows(directory / "choices.csv"))
    values = race_eval.compare(plan, trials)
    for name, recomputed in zip(("programs", "choices", "archives"), values, strict=True):
        expected = [{k: str(v) for k, v in item.items()} for item in recomputed]
        require(check_main.rows(directory / f"{name}.csv") == expected, f"archive {name} rows")
    require(race_eval.summarize(values[2]) == summary["estimates"], "archive contrasts")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=race_plan.PLAN.parent / "results")
    parser.add_argument(
        "--registered", type=Path, default=race_plan.PLAN.parent.parent / "results" / "registered"
    )
    args = parser.parse_args()
    summary = verify(args.results, args.registered)
    print(
        "Verified development choices across",
        summary["estimates"]["overall"]["archives"],
        "archives",
    )


if __name__ == "__main__":
    main()
