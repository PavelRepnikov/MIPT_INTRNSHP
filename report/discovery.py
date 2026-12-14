"""Reconstruct the Step 7 denominators from verified autonomous search archives."""

import argparse
import csv
import json
import tempfile
from collections import Counter
from pathlib import Path

from evaluator import simulator as sim
from experiments import parents, records
from search import logs
from search.repair import rules

from . import evidence


def _row(root, experiment, job, first):
    """Count search trials once per candidate, independent of later selections."""
    folder = root / "searches" / job["key"]
    history = logs.read(folder / "checkpoint.json")["history"]
    trials = [t["feedback"] for r in history for t in r["trials"]]
    diagnoses = [t["diagnosis"] for t in trials]
    decisions = job["decisions"]
    usage = job["usage"]
    candidates = [rules.review(r["trials"]) for r in history if r["status"] == "evaluated"]
    restricted = [r for r in history if r.get("edit", {}).get("allowed")]
    return {
        "study": experiment,
        "seed": job["seed"],
        "proposals": len(history),
        "invalid": usage["invalid"],
        "restricted": len(restricted),
        "invalid_restricted": sum(r["status"] == "invalid" for r in restricted),
        "retries": sum(r["operation"] == "repair" for r in history),
        "assigned": usage["charged_search"],
        "executed": len(trials),
        "lifted": job["milestones"].get("lifted", 0),
        "called_place": sum(d.get("driver_steps", {}).get("place", 0) > 0 for d in diagnoses),
        "observer_place": sum("place" in d["reached"] for d in diagnoses),
        "place_failure": sum(d["first"] == "place" for d in diagnoses),
        "stable_place_failures": sum(
            bool(d.get("stable")) for d in diagnoses if d["first"] == "place"
        ),
        "votes": sum(r["grasp_votes"] for r in candidates),
        "qualifying_candidates": sum(r["phase"] == "place" for r in candidates),
        "fresh": len(decisions),
        "eligible": sum(d["eligible"] for d in decisions),
        "flags": sum(d["flagged"] for d in decisions),
        "first_parent": first["parent"] if first else None,
        "first_flag": int(first["flagged"]) if first else None,
        "search_successes": sum(t["outcome"] == "success" for t in trials),
        "selected": job["research"]["slot"],
        "validation_wins": sum(p["validation"]["successes"] for p in job["curve"]),
        "validation_trials": usage["charged_validation"],
        "research_wins": job["research"]["successes"],
        "research_trials": usage["charged_research"],
        "ik_calls": usage["ik_calls"],
        "geometry_s": round(usage["geometry_s"], 3),
        "input_tokens": usage["live_input_tokens"],
        "output_tokens": usage["live_output_tokens"],
    }


def study(root):
    manifest, result = records.results(root)
    spec = manifest["spec"]
    if spec["methods"] != ["phase"] or list(spec["tasks"]) != [sim.PEG]:
        raise ValueError("Expected one phase-only peg pilot")
    cohort = parents.collect(root)
    first = {s["job"]: s["first"] for s in cohort["searches"]}
    rows = [_row(root, spec["id"], j, first[j["key"]]) for j in result["jobs"]]
    edits, checks = Counter(), Counter()
    for job in result["jobs"]:
        edits.update(d["phase"] or "unrestricted" for d in job["decisions"])
        for row in logs.read(root / "searches" / job["key"] / "checkpoint.json")["history"]:
            for trial in row["trials"]:
                d = trial["feedback"]["diagnosis"]
                if d["first"] == "place":
                    checks[d.get("clearance", {}).get("result", "unknown")] += 1
    return {
        "id": spec["id"],
        "revision": manifest["git"]["commit"],
        "active_s": result["active_s"],
        "usage": result["usage"],
        "fresh_phases": dict(edits),
        "search_trial_checks": dict(checks),
        "decisions": cohort["summary"]["all_decisions"],
        "first": cohort["summary"]["first_eligible"],
        "rows": rows,
    }


def read(archive):
    with tempfile.TemporaryDirectory() as path:
        root = Path(path) / "study"
        evidence.unpack(archive, root)
        return study(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+")
    parser.add_argument("--csv", type=Path, help="write one row per search, keeping zero yields")
    args = parser.parse_args()
    studies = [read(archive) for archive in args.archives]
    if len({s["id"] for s in studies}) != len(studies):
        raise ValueError("Each study may appear only once")
    if args.csv:
        rows = [r for s in studies for r in s["rows"]]
        with args.csv.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(studies, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
