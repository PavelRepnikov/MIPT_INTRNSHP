"""Sensitivity to interrupted assignments. All actual scores remain unchanged."""

import argparse
import json
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean

from study import analysis, design

from . import check_main, diagnostics

SCENARIOS = ("test_only", "panels", "direct_search", "matched_group")


def checkpoints(curves):
    """Include all extreme wins and the registered status of unavailable checkpoints."""
    options = []
    for p in curves:
        lo = sum(x == "success" for x in p["outcomes"])
        hi = lo + p["outcomes"].count("interrupted")
        possible = {(lo, p["checkpoint"], p["policy"]), (hi, p["checkpoint"], p["policy"])}
        if not p["policy"]:
            possible = {(0, 0, "")}
        elif p["outcomes"].count("interrupted") == len(p["outcomes"]):
            possible.add((0, 0, ""))
        options.append(possible)
    return {max(rows)[2] for rows in product(*options)}


def by_search(folder):
    searches = check_main.rows(folder / "searches.csv")
    skipped = {
        p["job"] for p in check_main.rows(folder / "proposals.csv") if p["status"] == "interrupted"
    }
    groups = {p.rsplit("/", 1)[0] for p in skipped}
    trials, checkpoints_by_job = defaultdict(list), defaultdict(list)
    for t in check_main.rows(folder / "panels.csv"):
        trials[t["job"], t["panel"], t["checkpoint"]].append(t["outcome"])
    for r in check_main.rows(folder / "curves.csv"):
        outcomes = trials[r["job"], "validation", r["checkpoint"]]
        checkpoints_by_job[r["job"]].append(
            {"checkpoint": int(r["checkpoint"]), "policy": r["policy"], "outcomes": outcomes}
        )
    for s in searches:
        job = s["job"]
        curves = checkpoints_by_job[job]
        slots = [r["checkpoint"] for r in curves]
        selected = checkpoints(curves)
        if s["policy"] not in selected:
            raise ValueError("Registered winner missing from possible choices")
        rates = [
            sum(t in ("interrupted", "success") for t in r["outcomes"]) / len(r["outcomes"])
            for r in curves
        ]
        panel = trials[job, "test", s["checkpoint"]]
        if len(panel) != int(s["assigned"]):
            raise ValueError("Missing assignment")
        yield {
            "job": job,
            "method": s["method"],
            "task": s["task"],
            "direct_search": job in skipped,
            "matched_group": job.rsplit("/", 1)[0] in groups,
            "lost_validation": sum(p["outcomes"].count("interrupted") for p in curves),
            "different_source_possible": len(selected) > 1,
            "lost_test": panel.count("interrupted"),
            "test": float(s["rate"]),
            "auc": float(s["auc"]),
            "test_upper": (int(s["wins"]) + panel.count("interrupted")) / len(panel),
            "auc_upper": float(analysis.area(rates, slots)),
            "auc_cap": float(analysis.area([1] * len(slots), slots)),
        }


def limits(item, metric, scenario):
    if scenario in ("direct_search", "matched_group") and item[scenario]:
        return 0.0, 1.0 if metric == "test" else item["auc_cap"]
    if scenario == "test_only" and metric == "auc":
        return item[metric], item[metric]
    if metric == "test" and scenario != "test_only" and item["different_source_possible"]:
        return 0.0, 1.0
    return item[metric], max(item[metric], item[metric + "_upper"])


def sensitivity(folder):
    results = json.loads((folder / "summary.json").read_text())
    rows = list(by_search(folder))
    effects = []
    for task, contrasts in results["contrasts"].items():
        tasks = design.PRIMARY if task == "ManiSkill" else (task,)
        for pair, values in contrasts.items():
            arms = [
                [r for r in rows if r["task"] in tasks and r["method"] == m]
                for m in pair.split("_minus_")
            ]
            if len({len(a) for a in arms}) != 1:
                raise ValueError("Unequal groups")
            for metric, ref in values.items():
                a, b = (mean(r[metric] for r in arm) for arm in arms)
                check_main.close(100 * (a - b), ref["effect_pp"], "observed contrast")
                effect = {
                    "task": task,
                    "contrast": pair,
                    "metric": metric,
                    "observed_pp": ref["effect_pp"],
                }
                for scenario in SCENARIOS:
                    l, r = ([limits(d, metric, scenario) for d in arm] for arm in arms)
                    low = 100 * (mean(v[0] for v in l) - mean(v[1] for v in r))
                    high = 100 * (mean(v[1] for v in l) - mean(v[0] for v in r))
                    effect[scenario + "_low_pp"] = round(low, 10)
                    effect[scenario + "_high_pp"] = round(high, 10)
                effects.append(effect)
    return rows, effects


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--registered", type=Path, required=True)
    args = parser.parse_args()
    rows, effects = sensitivity(args.registered)
    args.directory.mkdir(parents=True)
    diagnostics._csv(args.directory / "jobs.csv", rows)
    diagnostics._csv(args.directory / "contrasts.csv", effects)
    print("Interrupted proposals affect", sum(r["direct_search"] for r in rows), "searches")
    print(
        "Selections possibly affected by lost validation trials",
        sum(r["different_source_possible"] for r in rows),
    )
    print("Lost test assignments", sum(r["lost_test"] for r in rows))


if __name__ == "__main__":
    main()
