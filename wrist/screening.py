"""Replay the earlier validation comparison on a single disjoint 20 + 12 split."""

import argparse
import json
import tempfile
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean

import numpy as np

from experiments import records
from report import diagnostics, race_eval, race_order, race_plan
from search import logs, population
from study import design, register

from . import census, protocol
from .check import read, require

HERE = protocol.HERE / "screening"
LOCK = HERE / "priority.json"
RULES = ("two", "race", "all")
SCREEN, ASSESS = 20, 12


def priority(job, rows):
    """Reuse the original priority, explicitly covering empty and single-program archives."""
    by_slot = {r["slot"]: r["policy"] for r in rows if r["status"] == "evaluated"}
    if len(by_slot) >= 2 and min(by_slot) <= design.CHECKPOINTS[0]:
        return race_plan.archive(job, rows)
    checks = [
        next(iter(population.archive(rows[:n], 1, rank_arrivals=True)), None)
        for n in design.CHECKPOINTS
    ]
    order = population.archive(rows, job.slots, rank_arrivals=True)
    ids = dict.fromkeys([*reversed(checks), *order, *by_slot])
    return {
        "job": job.key,
        "task": job.task,
        "method": job.condition,
        "repetition": job.repetition,
        "checkpoints": checks,
        "priority": [{"slot": i, "policy": by_slot[i]} for i in ids if i is not None],
    }


def derive():
    data = census.verify_catalogue()
    reference = defaultdict(dict)
    for row in data["programs"]:
        reference[row["job"]][row["slot"]] = row["full"]
    groups = []
    for job in design.jobs(protocol.schedule()):
        path = protocol.ROOT / "search" / job.key
        rows = [logs.read(logs.folder(path, i) / "decision.json") for i in range(1, job.slots + 1)]
        group = priority(job, rows)
        require(
            {r["slot"]: r["policy"] for r in group["priority"]} == reference[job.key],
            "screening eligibility",
        )
        groups.append(group)
    scenes = data["scenes"]
    require(len(scenes) == len(set(scenes)) == SCREEN + ASSESS, "screen and score split")
    return {
        "question": register.publication(HERE / "PLAN.md"),
        "catalogue": register.publication(census.CATALOGUE),
        "code": {
            path.name: records.file_hash(path)
            for path in (
                Path(__file__),
                Path(race_plan.__file__),
                Path(race_eval.__file__),
                Path(race_order.__file__),
            )
        },
        "screen": scenes[:SCREEN],
        "assess": scenes[SCREEN:],
        "groups": groups,
    }


def freeze():
    if LOCK.exists() or (protocol.ROOT / "validation").exists() or protocol.SELECTION.exists():
        raise FileExistsError("Commit screening priorities before validation")
    protocol.require_clean()
    data = derive()
    logs.write(LOCK, data)
    return data


def verify():
    data = logs.read(LOCK)
    require(data == derive(), "screening commitment")
    commit = register.publication(LOCK)
    for name in ("catalogue", "question"):
        register.git("merge-base", "--is-ancestor", data[name], commit + "^")
    if protocol.SELECTION.exists():
        register.git(
            "merge-base", "--is-ancestor", commit, register.publication(protocol.SELECTION) + "^"
        )
    return data


def choose(group, values):
    """Accept only the screening matrix, with one row per eligible proposal."""
    slots = [item["slot"] for item in group["priority"]]
    require(set(slots) == set(values) and len(values) == len(slots), "screening programs")
    require(all(len(row) == SCREEN for row in values.values()), "screening width")
    if len(slots) < 2:
        only = slots[0] if slots else None
        return {k: (only, 20 * len(slots) if k == "all" else 40, []) for k in RULES}, {
            only: Fraction(1)
        }
    matrix = np.array([values[k] for k in slots], dtype=int)
    weights, total = race_order.exact(matrix)
    winners = {}
    for rule in RULES:
        if rule == "two" and group["checkpoints"][0] is None:
            winners[rule] = group["checkpoints"][1], 40, []
        else:
            winners[rule] = race_eval.choose(group, rule, lambda slot, i: values[slot][i])
    return winners, {k: Fraction(w, total) for k, w in zip(slots, weights, strict=True)}


def compare(group, screen, assess):
    slots = {r["slot"]: r["policy"] for r in group["priority"]}
    base = {"rep": group["repetition"], "arm": group["method"], "job": group["job"]}
    observed = {s: [int(x == "success") for x in screen[p]] for s, p in slots.items()}
    picks, weights = choose(group, observed)
    # First access to assessment scores is after all three decisions and the order sensitivity.
    outcomes = {s: assess[p] for s, p in slots.items()} or {None: ["empty"] * ASSESS}
    require(all(len(x) == ASSESS for x in outcomes.values()), "assessment width")
    control = picks["two"][0]
    averaged = sum(w * outcomes[s].count("success") for s, w in weights.items())
    exposure = sum(screen[p].count("interrupted") for p in slots.values())
    for rule, (slot, cost, visits) in picks.items():
        a, b = outcomes[slot], outcomes[control]
        pairs = list(zip(a, b, strict=True))
        gains = sum(x == "success" and y != "success" for x, y in pairs)
        losses = sum(x != "success" and y == "success" for x, y in pairs)
        same = slots.get(slot) == slots.get(control)
        yield {
            **base,
            "programs": len(slots),
            "rule": rule,
            "slot": slot,
            "policy": slots.get(slot),
            "cost": cost,
            "allocations": json.dumps(visits, separators=(",", ":")),
            "screen_missing": exposure,
            "missing": a.count("interrupted"),
            "wins": a.count("success"),
            "two": b.count("success"),
            "changed": not same,
            "gains": gains,
            "losses": losses,
            "net": gains - losses,
            "low": gains - losses - (0 if same else b.count("interrupted")),
            "high": gains - losses + (0 if same else a.count("interrupted")),
            "order_wins": float(averaged) if rule == "race" else None,
            "order_weights": json.dumps({str(s): str(w) for s, w in weights.items()})
            if rule == "race"
            else None,
        }


def summarize(rows):
    n = len(rows)
    require(n == protocol.REPEATS, "complete screening pool")
    net = [r["net"] for r in rows]
    scale = 100 / ASSESS
    result = {
        key: sum(r[key] for r in rows)
        for key in ("cost", "wins", "changed", "gains", "losses", "missing", "screen_missing")
    }
    result.update(
        searches=n,
        positions=ASSESS * n,
        rate=scale * result["wins"] / n,
        effect_pp=scale * mean(net),
        pairs=[sum(x > 0 for x in net), net.count(0), sum(x < 0 for x in net)],
        missing_bounds_pp=[scale * mean(r[k] for r in rows) for k in ("low", "high")],
        omit_one_pp=[scale * (sum(net) - x) / (n - 1) for x in net],
    )
    if rows[0]["rule"] == "race":
        result["order_rate"] = scale * mean(r["order_wins"] for r in rows)
        result["order_effect_pp"] = scale * mean(r["order_wins"] - r["two"] for r in rows)
    return result


def export(trials, out):
    lock = verify()
    rows = read(trials)
    table = {(r["policy"], int(r["scene"])): r["outcome"] for r in rows}
    require(len(table) == len(rows), "distinct diagnostic trials")

    def panel(key):
        return {
            r["policy"]: [table[r["policy"], s] for s in lock[key]]
            for g in lock["groups"]
            for r in g["priority"]
        }

    results = []
    screen, assess = panel("screen"), panel("assess")
    for group in lock["groups"]:
        results.extend(compare(group, screen, assess))
    info = {
        arm: {
            rule: summarize([r for r in results if r["arm"] == arm and r["rule"] == rule])
            for rule in RULES
        }
        for arm in protocol.METHODS
    }
    out.mkdir(parents=True)
    diagnostics._csv(out / "choices.csv", results)
    diagnostics._json(out / "summary.json", info)
    print(len(results), "decisions with disjoint screening and evaluation layouts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "analyze", "check"))
    parser.add_argument("--trials", type=Path, default=census.HERE / "results" / "trials.csv")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.action == "analyze":
        export(args.trials, args.out)
    elif args.action == "check":
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "screening"
            export(args.trials, folder)
            same_directory(args.out, folder)
    else:
        info = freeze() if args.action == "freeze" else verify()
        print(len(info["groups"]), "screening priorities")


if __name__ == "__main__":
    main()
