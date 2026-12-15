"""Compare validation rules in a fixed archive, without revising any original choice."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from collection import pool
from experiments import records
from search import logs
from study import design, register

from . import diagnostics, race_plan, rank_eval, rank_plan
from .race_plan import HALF, PLAN, ROOT

RULES = ("two", "race", "all", "maximum")


def run(*, audit):
    race_plan.frozen()
    plan = logs.read(PLAN)
    lock = register.verify(history=True, runtime=not audit)
    commit = register.publication(PLAN)
    selection = register.check_selection(logs.read(register.SELECTION))
    register.git("merge-base", "--is-ancestor", selection, commit + "^")
    identity = {
        "id": race_plan.ID,
        "plan": plan,
        "plan_commit": commit,
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "collector": records.file_hash(Path(rank_eval.__file__)),
        "jobs": plan["schedule"],
        "episodes": plan["episodes"],
    }
    jobs = {
        j.key: j
        for j in design.jobs(lock["plan"])
        if j.task in design.PRIMARY and j.condition in rank_plan.METHODS
    }
    return rank_eval.collect(ROOT, identity, jobs, plan["groups"], lock["simulators"], audit=audit)


def choose(group, rule, observe):
    """The callback reveals just one native bit from this fold's screening panel."""
    slots = [item["slot"] for item in group["priority"]]
    n = len(slots)
    if not 2 <= n <= 10 or len(set(slots)) != n:
        raise ValueError("Invalid program set")
    spent = []

    def tally(slot, start, end):
        if not 0 <= start <= end <= HALF or slot not in slots:
            raise ValueError("Allocation outside this archive")
        score = sum(observe(slot, i) for i in range(start, end))
        spent.append({"slot": slot, "start": start, "end": end, "wins": score})
        return score

    if rule == "two":
        early, late = group["checkpoints"]
        a, b = (tally(s, 0, HALF) for s in (early, late))
        selected = early if a > b else late
    elif rule == "race":
        initial = {s: tally(s, 0, 4) for s in slots}
        finalists = sorted(slots, key=lambda s: -initial[s])[:2]
        stop = 4 + HALF - 2 * n
        final = {s: initial[s] + tally(s, 4, stop) for s in finalists}
        selected = max((s for s in slots if s in final), key=final.__getitem__)
    elif rule == "all":
        selected = max(slots, key=lambda s: tally(s, 0, HALF))
    else:
        raise ValueError("Use a screening rule")
    cost = sum(x["end"] - x["start"] for x in spent)
    if cost != (HALF * n if rule == "all" else 2 * HALF):
        raise ValueError("Unexpected validation cost")
    return selected, cost, spent


def outcomes(group, scenes, values):
    """Only native success counts. Losses, partial episodes and errors score zero."""
    if len(set(scenes)) != 2 * HALF or len(scenes) != 2 * HALF:
        raise ValueError("Expected two disjoint panels")
    slots = {r["slot"]: r["policy"] for r in group["priority"]}
    base = {k: group[k] for k in ("job", "task", "method", "repetition")}
    wins = {s: [values[group["task"], p, i] == "success" for i in scenes] for s, p in slots.items()}
    programs = [
        {
            **base,
            "slot": s,
            "policy": slots[s],
            "wins_x": sum(z[:HALF]),
            "wins_y": sum(z[HALF:]),
            "wins": sum(z),
        }
        for s, z in wins.items()
    ]
    folds = []
    for half, screen in enumerate(("X", "Y")):
        i = HALF * half
        j = HALF - i
        observed = {s: v[i : i + HALF] for s, v in wins.items()}
        selected = {
            rule: choose(group, rule, lambda s, k, data=observed: data[s][k]) for rule in RULES[:-1]
        }
        # Access the assessment half only after fixing all three feasible choices.
        score = {s: sum(v[j : j + HALF]) for s, v in wins.items()}
        selected["maximum"] = (max(slots, key=score.__getitem__), 0, [])
        control = selected["two"][0]
        for rule, (s, cost, allocations) in selected.items():
            paired = list(zip(wins[s][j : j + HALF], wins[control][j : j + HALF], strict=True))
            folds.append(
                {
                    **base,
                    "screen": screen,
                    "rule": rule,
                    "slot": s,
                    "policy": slots[s],
                    "cost": cost,
                    "allocations": json.dumps(allocations, separators=(",", ":")),
                    "assessment": score[s],
                    "two": score[control],
                    "different": s != control,
                    "gain": sum(a and not b for a, b in paired),
                    "loss": sum(b and not a for a, b in paired),
                }
            )
    return programs, folds


def compare(plan, cases):
    expected = {
        (t["task"], t["policy"], scene)
        for t in plan["schedule"]
        for scene in plan["panels"][t["task"]]
    }
    values = {(c["task"], c["policy"], c["scene"]): c["outcome"] for c in cases}
    if set(values) != expected or len(values) != len(cases) or len(cases) != plan["episodes"]:
        raise ValueError("Duplicate or missing development assignment")
    programs, folds, archives = [], [], []
    for group in plan["groups"]:
        rows, choices = outcomes(group, plan["panels"][group["task"]], values)
        programs.extend(rows)
        folds.extend(choices)
        best = max(rows, key=lambda x: x["wins"])
        archive = {k: group[k] for k in ("job", "task", "method", "repetition")}
        archive.update(
            programs=len(rows),
            positive=sum(x["wins"] > 0 for x in rows),
            best_slot=best["slot"],
            best_wins=best["wins"],
        )
        for rule in RULES:
            pair = [r for r in choices if r["rule"] == rule]
            for metric in ("assessment", "different", "gain", "loss", "cost"):
                archive[f"{rule}_{metric}"] = sum(r[metric] for r in pair)
        archives.append(archive)
    return programs, folds, archives


def summarize(archives):
    groups = {(x["task"], x["method"], x["repetition"]) for x in archives}
    expected = {
        (task, m, r) for task in design.PRIMARY for m in rank_plan.METHODS for r in range(1, 31)
    }
    if groups != expected or len(groups) != len(archives):
        raise ValueError("Incomplete matched repetitions")
    summary = {}
    for task, method in [
        (None, None),
        *((t, m) for t in design.PRIMARY for m in rank_plan.METHODS),
    ]:
        label = f"{task}/{method}" if task else "overall"
        rows = [x for x in archives if not task or (x["task"], x["method"]) == (task, method)]
        data = {
            "archives": len(rows),
            "programs": sum(x["programs"] for x in rows),
            "positive": sum(x["best_wins"] > 0 for x in rows),
            "at_least_eight": sum(x["best_wins"] >= 8 for x in rows),
            "best_counts": dict(
                sorted(Counter(str(x["best_wins"]) for x in rows).items(), key=lambda z: int(z[0]))
            ),
        }
        for rule in RULES:
            values = {
                k: sum(x[f"{rule}_{k}"] for x in rows)
                for k in ("assessment", "different", "gain", "loss", "cost")
            }
            if (
                values["assessment"] - sum(x["two_assessment"] for x in rows)
                != values["gain"] - values["loss"]
            ):
                raise ValueError("Inconsistent layout comparisons")
            if rule != "two":
                blocks = [
                    100
                    * mean(
                        x[f"{rule}_assessment"] - x["two_assessment"]
                        for x in rows
                        if x["repetition"] == r
                    )
                    / (2 * HALF)
                    for r in range(1, 31)
                ]
                values["minus_two"] = rank_eval.estimate(blocks)
            data[rule] = values
        summary[label] = data
    return summary


def export(output, plan, cases, usage):
    programs, folds, archives = compare(plan, cases)
    estimates = summarize(archives)
    output.mkdir(parents=True, exist_ok=False)
    diagnostics._json(
        output / "summary.json", {"study": plan["study"], "usage": usage, "estimates": estimates}
    )
    diagnostics._csv(output / "programs.csv", programs)
    diagnostics._csv(output / "choices.csv", folds)
    diagnostics._csv(output / "archives.csv", archives)
    diagnostics._csv(
        output / "trials.csv",
        [{**r, "events": json.dumps(r["events"], sort_keys=True)} for r in cases],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "export"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    audit = args.action == "export"
    if bool(args.output) != audit:
        parser.error("--output is required for export only")
    _, cases, usage = run(audit=audit)
    if audit:
        export(args.output, logs.read(PLAN), cases, usage)
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
