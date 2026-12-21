"""A secondary, training-only proposal for a companion when native scores are tied."""

import argparse
from collections import Counter
from functools import lru_cache
from math import sqrt
from pathlib import Path
from statistics import mean

from discovery import evolution, lab, sensors
from discovery.design import check
from experiments import records
from search import logs

from . import journal, plan, tables

PLAN = plan.HERE / "TIES_RU.md"
FROZEN = plan.HERE / "receipts/alternatives.json"
OBSERVED = plan.HERE / "alternatives.json"
INTERVALS = 20


def samples(hand):
    check(len(hand) > 0 and all(len(x) == 4 for x in hand), "hand telemetry")
    n = len(hand) - 1
    return tuple(hand[(2 * n * i + INTERVALS) // (2 * INTERVALS)] for i in range(INTERVALS + 1))


def square(a, b):
    return sum((x - y) ** 2 for u, v in zip(a, b, strict=True) for x, y in zip(u, v, strict=True))


def compare(prior, parent, trajectory):
    """Select using training outcomes and public measurements only."""
    active = evolution.leader(prior)
    check((active[1]["name"] if active else None) == parent, "same parent")
    if not active:
        return {"status": "empty"}
    row, v = active
    wins, errors, turn, _ = evolution.rank(row, v)
    if wins:
        return {"status": "wins"}
    if errors:
        return {"status": "errors"}
    candidates = []
    for earlier, alt in evolution.variants(prior):
        if earlier["turn"] >= turn or evolution.rank(earlier, alt)[:2] != (0, 0):
            continue
        a, b = trajectory(row, v), trajectory(earlier, alt)
        check(len(a) == len(b) == plan.SPEC.train * (INTERVALS + 1), "complete signatures")
        distance = square(a, b)
        candidates.append(
            (
                (distance, earlier["turn"], -alt["v"]),
                {"name": alt["name"], "mm": round(sqrt(distance / len(a)), 6)},
            )
        )
    if not candidates:
        return {"status": "alone"}
    ordered = [v for _, v in sorted(candidates, reverse=True, key=lambda x: x[0])]
    return {"status": "tied", "chosen": ordered[0]["name"], "pool": ordered}


def training_series(base, task):
    seeds = logs.read(base / "manifest.json")["panels"][task]["train"]

    @lru_cache(maxsize=32)
    def read(phase, policy):
        values = []
        for seed in seeds:
            packet = logs.read(journal.episode_path(base, phase, task, policy, seed))
            check(
                (packet["binding"]["policy"], packet["binding"]["seed"]) == (policy, seed),
                "sensor identity",
            )
            values.extend(samples(packet["result"]["hand"]))
        return values

    return lambda row, v: read("prefix" if row["arm"] == "prefix" else "fork", v["policy"])


def select(root):
    receipt = journal.receipt(root, "fork")
    requests, unique = [], {}
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            trajectory = training_series(base, task)
            rows = journal.proposals(base, task)
            for _, slot in lab.schedule(plan.SPEC):
                if slot.key != task or slot.turn <= 2:
                    continue
                prior = [rows[n] for n in slot.history()]
                parent = rows[slot.name]["leader"]
                result = compare(prior, parent, trajectory)
                info = {"repeat": i, "task": task, "leader": parent}
                number = None
                if result["status"] == "tied":
                    key = (i, task, parent, tuple(sorted(c["name"] for c in result["pool"])))
                    record = {**info, **result}
                    if key not in unique:
                        unique[key] = (len(unique) + 1, record)
                    number, saved = unique[key]
                    check(saved == record, "identical comparison")
                requests.append(
                    {**info, "call": slot.name, "status": result["status"], "case": number}
                )
    check(len(requests) == 42, "all requests with potential history")
    return {
        "fork": receipt,
        "plan": records.file_hash(PLAN),
        "code": records.file_hash(Path(__file__)),
        "requests": requests,
        "cases": [{"case": n, **entry} for n, entry in unique.values()],
    }


def count(panel, name, key):
    def event(item):
        if key == "success":
            return item["outcome"] == "success"
        return any(e.split("=")[0] == key for e in item["milestones"].split())

    items = panel[name]
    return {i for i, t in enumerate(items) if event(t)}


def comparison(case, panel):
    """Only sealed validation sets are opened here. No new episode or policy evaluation."""
    key = "lifted" if case["task"] == "peg" else "piece_1_lifted"
    leader = case["leader"]
    alternatives = [c["name"] for c in case["pool"]]
    records_in = [panel[n] for n in (leader, *alternatives)]
    starts = [r["seed"] for r in records_in[0]]
    check(
        len(starts) == plan.SPEC.validation
        and all([t["seed"] for t in items] == starts for items in records_in),
        "paired validation evidence",
    )

    def counts(name):
        data = {"faults": sum(r["outcome"] in sensors.FAULTS for r in panel[name])}
        for event, field in (("success", "wins"), (key, "lifts")):
            a = count(panel, leader, event)
            b = count(panel, name, event)
            data.update({field: len(b), field + "_gained": len(b - a), field + "_lost": len(a - b)})
        return data

    scores = {n: counts(n) for n in alternatives}
    return {
        **{k: case[k] for k in ("repeat", "task", "case")},
        "leader": counts(leader),
        "farthest": scores[case["chosen"]],
        "uniform": {k: mean(s[k] for s in scores.values()) for k in scores[case["chosen"]]},
        "alternatives": scores,
    }


def observe(root, data):
    receipt = journal.receipt(root, "validation")
    cases = []
    for i in journal.REPEATS:
        for task in plan.SPEC.tasks:
            panel = {}
            for x in tables.assignments(root, i, task, "validation"):
                panel.setdefault(x["version"], []).append(x)
            cases.extend(
                comparison(c, panel) for c in data["cases"] if (c["repeat"], c["task"]) == (i, task)
            )
    return {
        "selection": logs.digest(data),
        "validation": receipt,
        "opportunities": dict(Counter(x["status"] for x in data["requests"])),
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--evaluate", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = select(args.root)
    if args.freeze:
        check(not FROZEN.exists(), "new alternatives")
        check(
            not any(
                (journal.folder(args.root, i) / "validation").exists() for i in journal.REPEATS
            ),
            "validation closed",
        )
        logs.write(FROZEN, data)
    check(data == logs.read(FROZEN), "training choices")
    print(len(data["cases"]), "unique pools", Counter(x["status"] for x in data["requests"]))
    if not args.freeze:
        observed = observe(args.root, data)
        if args.evaluate:
            check(not OBSERVED.exists(), "new readout")
            logs.write(OBSERVED, observed)
        check(observed == logs.read(OBSERVED), "matched validation comparisons")
        for task in plan.SPEC.tasks:
            cases = [c for c in observed["cases"] if c["task"] == task]
            print(task, len(cases))
            for k in ("leader", "farthest", "uniform"):
                if cases:
                    print(k, {key: round(sum(c[k][key] for c in cases), 3) for key in cases[0][k]})


if __name__ == "__main__":
    main()
