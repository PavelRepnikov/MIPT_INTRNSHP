"""Build the validation allocation explorer after checking every paired decision."""

import argparse
import json
from pathlib import Path

from search import evaluation, logs

from . import (
    branch_eval,
    branch_plan,
    check_main,
    check_race,
    portability_eval,
    race_order,
    race_plan,
    standalone,
    uptake_eval,
)

TEMPLATE = Path(__file__).with_name("race.html")


def symbol(outcome):
    if outcome == "success":
        return "+"
    if outcome == "interrupted":
        return "?"
    if outcome in evaluation.ERRORS:
        return "!"
    return "-"


def paired_measurements(root, plan):
    if plan.get("study") != race_plan.ID:
        return {}
    paired = root.parent / "uptake" / "results"
    uptake_eval.verify_tables(root / "results", paired)
    entries = check_main.rows(paired / "programs.csv")
    values = {(r["job"], int(r["slot"])): r for r in entries}
    check_main.require(
        len(values) == len(entries)
        and {k: v["policy"] for k, v in values.items()}
        == {
            (g["job"], s["slot"]): s["policy"]
            for g in plan["groups"]
            if g["task"] == race_plan.PEG
            for s in g["priority"]
        },
        "paired source identity",
    )
    return values


def order_sensitivity(root, registered, plan):
    if plan.get("study") != race_plan.ID:
        return {}, {}
    decisions, totals = race_order.evaluate(root / "results", registered)
    order = root / "orders"
    check_main.require(
        json.loads((order / "summary.json").read_text()) == totals
        and check_main.rows(order / "decisions.csv")
        == [{k: str(v) for k, v in row.items()} for row in decisions],
        "screening order sensitivity",
    )
    return {
        (r["job"], r["screen"]): {
            "probabilities": json.loads(r["probabilities"]),
            "expected": r["expected"],
        }
        for r in decisions
    }, totals["overall"]


def transfer(root, plan, choices):
    """Match the transfer experiment to the original screen and verify the paired bits."""
    if plan.get("study") != race_plan.ID:
        return {}, {}
    folder = root.parent / "portability" / "results"
    summary = portability_eval.verify(folder)
    trials = check_main.rows(folder / "trials.csv")
    observed = {}
    for trial in trials:
        src = trial["task"], trial["policy"]
        observed.setdefault(src, {})[trial["scene"]] = trial["outcome"]
    selected = {}
    for row in check_main.rows(folder / "decisions.csv"):
        key = row["job"], row["screen"], row["rule"]
        original = choices[key]
        check_main.require(
            key not in selected
            and row["rule"] != "maximum"
            and all(
                row[k] == original[k] for k in ("slot", "task", "policy", "method", "repetition")
            ),
            "frozen choice identity",
        )
        task = row["task"]
        a = observed[task, row["policy"]]
        b = observed[task, choices[key[0], key[1], "two"]["policy"]]
        check_main.require(a.keys() == b.keys() and len(a) == 200, "paired transfer starts")
        xa = {k for k, v in a.items() if v == "success"}
        xb = {k for k, v in b.items() if v == "success"}
        values = {
            "wins": len(xa),
            "gain": len(xa - xb),
            "loss": len(xb - xa),
            "missing": list(a.values()).count("interrupted"),
        }
        check_main.require(all(int(row[k]) == v for k, v in values.items()), "new-start scores")
        selected[key] = values
    check_main.require(
        selected.keys() == {k for k in choices if k[2] != "maximum"}, "all feasible choices"
    )
    return selected, summary["estimates"]["overall"]


def continuations(plan, fresh):
    """Match the two whole continuations. Neither scores nor folds enter the founder rule."""
    if plan.get("study") != race_plan.ID:
        return {}
    decisions = branch_plan.verify()
    paired = []
    for decision in decisions:
        row = dict(decision)
        for arm in branch_plan.METHODS:
            job = row[arm + "_job"]
            for rule in branch_eval.RULES:
                row[arm + "_" + rule] = sum(fresh[job, f, rule]["wins"] for f in ("X", "Y"))
        paired.append(row)
    result = {}
    for rule in branch_eval.RULES:
        effect = branch_eval.advantage(paired, rule, "phase_view", {})["effect_pp"]
        actual = sum(r[r["phase_view"] + "_" + rule] for r in paired)
        positions = len(paired) * branch_eval.POSITIONS
        result[rule] = {
            "wins": actual,
            "positions": positions,
            "expected": actual - effect * positions / 100,
            "effect": effect,
        }
    return {"pairs": paired, "overall": result}


def assemble(root, registered):
    folder = root / "results"
    summary = check_race.verify(folder, registered)
    plan = logs.read(race_plan.PLAN)
    if logs.read(root / "plan.json") != plan:
        raise ValueError("Unexpected validation plan")
    programs = {
        (x["job"], int(x["slot"])): x for x in check_main.rows(registered / "proposals.csv")
    }
    trials = {
        (x["task"], x["policy"], int(x["scene"])): symbol(x["outcome"])
        for x in check_main.rows(folder / "trials.csv")
    }
    choices = {
        (x["job"], x["screen"], x["rule"]): x for x in check_main.rows(folder / "choices.csv")
    }
    masks = paired_measurements(root, plan)
    orders, sensitivity = order_sensitivity(root, registered, plan)
    fresh, transfer_summary = transfer(root, plan, choices)
    # This includes eligible programs even if the outcome is zero on all layouts.
    archives = []
    for group in plan["groups"]:
        task, key = group["task"], group["job"]
        slots = []
        priority = [p["slot"] for p in group["priority"]]
        for slot in range(1, 11):
            p = programs[key, slot]
            item = {
                k: p[k]
                for k in ("slot", "origin", "operation", "status", "parent", "allowed", "successes")
            }
            if slot in priority:
                item["order"] = priority.index(slot) + 1
                item["result"] = "".join(
                    trials[task, p["policy"], scene] for scene in plan["panels"][task]
                )
            if (key, slot) in masks:
                v = masks[key, slot]
                item["measurement"] = {
                    k: v[k]
                    for k in (
                        "direct",
                        "origin",
                        "anchor",
                        "selected",
                        "action_change",
                        "matched",
                        "full_native",
                        "masked_native",
                        "full_only",
                        "masked_only",
                        "loss_to_fault",
                    )
                }
            slots.append(item)
        decisions = {}
        for screen in ("X", "Y"):
            by_rule = {}
            for rule in ("two", "race", "all", "maximum"):
                c = choices[key, screen, rule]
                budgets = [0] * 10
                for a in json.loads(c["allocations"]):
                    i = a["slot"] - 1
                    budgets[i] = max(budgets[i], a["end"])
                by_rule[rule] = {
                    "slot": int(c["slot"]),
                    "cost": int(c["cost"]),
                    "prefix": budgets,
                    "wins": int(c["assessment"]),
                }
                if fresh and rule != "maximum":
                    by_rule[rule]["transfer"] = fresh[key, screen, rule]
            if orders:
                by_rule["race"]["shuffle"] = orders[key, screen]
            decisions[screen] = by_rule
        archives.append(
            {k: group[k] for k in ("job", "task", "method", "repetition", "checkpoints")}
            | {"slots": slots, "decisions": decisions}
        )
    return {
        "summary": summary,
        "archives": archives,
        "orders": sensitivity,
        "transfer": transfer_summary,
        "branch": continuations(plan, fresh),
        "panels": plan["panels"],
        "boards": plan["boards"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=race_plan.PLAN.parent)
    parser.add_argument(
        "--registered", type=Path, default=race_plan.PLAN.parent.parent / "results" / "registered"
    )
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = assemble(args.root, args.registered)
    html = standalone.page(TEMPLATE.read_text(), data)
    path = args.root / "index.html"
    if args.verify:
        if path.read_text() != html:
            raise ValueError("Rendered content differs")
    else:
        with path.open("x") as stream:
            stream.write(html)
    print("Verified", len(data["archives"]), "archives and both folds", path)


if __name__ == "__main__":
    main()
