"""Locate opportunities for a new experiment without changing a selection or score."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from evaluator import simulator as sim
from study import design

from . import check_main, diagnostics

TARGET = {sim.PEG: "entry", sim.PROCEDURAL: "aligned", sim.TOOLHANG: "assembled"}


def profile(job, trials, stages, lineage):
    """How far did any single proposal get? Never pool success over several programs."""
    search = defaultdict(Counter)
    scenes = defaultdict(set)
    target = TARGET[job["task"]]
    for row in trials:
        slot = int(row["slot"])
        if row["scene"] in scenes[slot]:
            raise ValueError("Repeated assignment")
        scenes[slot].add(row["scene"])
        if row["status"] != "evaluated":
            continue
        scores = search[slot]
        for k in ("grasp", "lift", target):
            scores["target" if k == target else k] += bool(row[k])
        scores["arrival"] += row["arrival"] == "True"
        scores["native"] += row["outcome"] == "success"
    if (
        set(search) != {int(p["slot"]) for p in stages}
        or not scenes
        or any(group != scenes[1] for group in scenes.values())
    ):
        raise ValueError("Incomplete eligible program table or layout set")

    def best(metric, upper=None):
        return max((s[metric] for i, s in search.items() if not upper or i <= upper), default=0)

    founder = best("native", design.FOUNDERS)
    final = best("native")
    if founder != int(lineage["founder_wins"]) or final != int(lineage["final_search_wins"]):
        raise ValueError("Different native leader score")
    return {
        "job": job["job"],
        "task": job["task"],
        "method": job["method"],
        "programs": len(search),
        "panel": len(scenes[1]),
        **{"max_" + k: best(k) for k in ("grasp", "lift", "arrival", "target")},
        "founder_wins": founder,
        "max_native": final,
        "first_positive_slot": min((i for i, s in search.items() if s["native"]), default=None),
        "first_eligible_slot": min(
            (int(s["slot"]) for s in stages if s["eligible"] == "True"), default=None
        ),
        "flagged_program": any(s["flag"] == "True" for s in stages),
        "eligible_parent": int(job["eligible"]) > 0,
        "redirected": int(job["redirects"]) > 0,
        "chosen_search": int(lineage["chosen_search_wins"]),
        "chosen_validation": int(lineage["chosen_validation_wins"]),
        "origin": lineage["origin"],
        "mutated": lineage["has_mutation"] == "True",
        "test": int(job["wins"]),
        "assigned": int(job["assigned"]),
    }


def coverage(items):
    return {
        "jobs": len(items),
        "empty_search": sum(not x["programs"] for x in items),
        **{
            f"{k}_at_least_{n}": sum(x["max_" + k] >= n for x in items)
            for k in ("grasp", "lift", "arrival", "target", "native")
            for n in (1, 2)
        },
        "positive_founders": sum(x["founder_wins"] > 0 for x in items),
        "improved_search": sum(x["max_native"] > x["founder_wins"] for x in items),
        "first_win_after_founders": sum(x["max_native"] > 0 == x["founder_wins"] for x in items),
        "eligible_candidate": sum(x["first_eligible_slot"] is not None for x in items),
        "flagged_candidate": sum(x["flagged_program"] for x in items),
        "used_eligible_parent": sum(x["eligible_parent"] for x in items),
        "any_redirection": sum(x["redirected"] for x in items),
        "chosen_search_positive": sum(x["chosen_search"] > 0 for x in items),
        "chosen_validation_positive": sum(x["chosen_validation"] > 0 for x in items),
        "test_positive": sum(x["test"] > 0 for x in items),
        "test_wins": sum(x["test"] for x in items),
        "wins_without_search_success": sum(x["test"] for x in items if not x["max_native"]),
        "wins_without_validation_success": sum(
            x["test"] for x in items if not x["chosen_validation"]
        ),
        "wins_without_both": sum(
            x["test"] for x in items if not (x["max_native"] or x["chosen_validation"])
        ),
        "zero_after_positive_validation": sum(
            x["test"] == 0 < x["chosen_validation"] for x in items
        ),
    }


def headroom(items):
    """Mechanical upper bounds, conditional on exactly the observed set of switched searches."""
    total = sum(r["assigned"] for r in items)
    if not items or not total or len({r["assigned"] for r in items}) != 1:
        raise ValueError("Expected matched searches with the same test panel size")
    difference = sum(x["left"] - x["right"] for x in items)
    result = {
        "jobs": len(items),
        "assigned": total,
        "effect_pp": 100 * difference / total,
        "first_divergence": dict(Counter(r["reason"] for r in items)),
    }
    for key in ("permission_first", "redirected"):
        subset = [x for x in items if x[key]]
        capacity = sum(x["assigned"] for x in subset)
        remaining = sum(x["assigned"] - x["left"] for x in subset)
        baseline = sum(x["right"] for x in subset)
        result[key] = {
            "jobs": len(subset),
            "different_selections": sum(not r["same_selection"] for r in subset),
            "observed_contribution_pp": 100 * sum(x["left"] - x["right"] for x in subset) / total,
            "upper_contribution_pp": 100 * (capacity - baseline) / total,
            "upper_total_pp": 100 * (difference + remaining) / total,
            "extra_wins_possible": remaining,
        }
    return result


def summarize(reg, diag):
    read = check_main.rows
    jobs = read(reg / "searches.csv")
    lineages = {r["job"]: r for r in read(diag / "lineages.csv")}
    trials, eligible = defaultdict(list), defaultdict(list)
    for name, by_job in [("search_trials", trials), ("opportunities", eligible)]:
        for x in read(diag / (name + ".csv")):
            by_job[x["job"]].append(x)
    profiles = {
        r["job"]: profile(r, trials[r["job"]], eligible[r["job"]], lineages[r["job"]]) for r in jobs
    }
    if set(profiles) != set(trials) or len(profiles) != len(jobs) or set(profiles) != set(lineages):
        raise ValueError("Missing or repeated search")

    results = json.loads((reg / "summary.json").read_text())
    matches = []
    for row in read(diag / "pairs.csv"):
        if (row["left"], row["right"]) != ("clearance", "phase"):
            continue
        task = row["task"]
        left, right = [profiles[f"{task}/{row['seed']}/{m}"] for m in ("clearance", "phase")]
        if left["assigned"] != right["assigned"] or (
            row["reason"] == "permission" and not left["redirected"]
        ):
            raise ValueError("Inconsistent activation")
        matches.append(
            {
                "task": task,
                "seed": row["seed"],
                "reason": row["reason"],
                "permission_first": row["reason"] == "permission",
                "redirected": left["redirected"],
                "same_selection": row["same_selection"] == "True",
                "left": left["test"],
                "right": right["test"],
                "assigned": left["assigned"],
            }
        )
    if len(matches) * len(design.METHODS) != len(jobs) or len(
        {(x["task"], x["seed"]) for x in matches}
    ) != len(matches):
        raise ValueError("Missing C versus B match")
    breakdown = {}
    for key in ("ManiSkill", *design.TASKS):
        tasks = design.PRIMARY if key == "ManiSkill" else (key,)
        local = [r for r in profiles.values() if r["task"] in tasks]
        part = headroom([x for x in matches if x["task"] in tasks])
        check_main.close(
            part["effect_pp"],
            results["contrasts"][key]["clearance_minus_phase"]["test"]["effect_pp"],
            "primary estimate",
        )
        breakdown[key] = {
            "activation": part,
            "methods": {
                m: coverage([r for r in local if r["method"] == m]) for m in design.METHODS
            },
        }
    return list(profiles.values()), breakdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--registered", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, required=True)
    args = parser.parse_args()
    profiles, breakdown = summarize(args.registered, args.diagnostics)
    args.directory.mkdir(parents=True)
    diagnostics._csv(args.directory / "jobs.csv", profiles)
    diagnostics._json(args.directory / "summary.json", breakdown)
    print(f"Audited {len(profiles)} searches")


if __name__ == "__main__":
    main()
