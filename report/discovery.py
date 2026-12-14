"""Reconstruct the Step 7 denominators from verified autonomous search archives."""

import argparse
import csv
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from evaluator import protocol, robot, vision
from evaluator import simulator as sim
from experiments import parents, records
from search import logs
from search.repair import rules

from . import evidence

# These are evaluator-only milestones counted after selection. Each refers to
# the first part, which is the earliest bottleneck on the two assembly tasks.
_STAGES = {
    sim.PEG: ("", "entered"),
    sim.PROCEDURAL: ("", "aligned"),
    sim.TOOLHANG: ("frame_", "assembled"),
    sim.ASSEMBLY: ("piece_1_", "first_piece_assembled"),
}


def _peg_rotations(folder):
    """Post-hoc reset geometry only. Compare the two equivalent vertical jaw orientations."""
    turns = {}
    for path in sorted((folder / "starts").glob("*.bin")):
        raw = path.read_bytes()
        if hashlib.sha256(raw[32:]).digest() != raw[:32]:
            raise ValueError(f"Corrupt saved frame {path.name}")
        obs = protocol.decode(raw[96:], False)
        fit = vision.landmarks(obs, "peg")
        if fit is None:
            turns[path.stem] = None
            continue
        rel = robot.fk(obs.qpos)[:3, :3].T @ fit["pose"][:3, :3]
        angles = []
        for sign in (-1, 1):
            relative = rel @ np.diag([sign, -sign, -1])
            angle = np.arccos(np.clip((np.trace(relative) - 1) / 2, -1, 1))
            angles.append(round(float(np.degrees(angle))))
        turns[path.stem] = sorted(angles)
    return turns


def _curve(experiment, job, history):
    """Track cumulative maxima separately. The leaders can differ across metrics."""
    best = dict.fromkeys(("success", "transport", "place"), 0)
    batch = job["usage"]["charged_search"] // len(history)
    eligible = {d["slot"]: d["flagged"] for d in job["decisions"] if d["eligible"]}
    for row in history:
        counts = Counter()
        if row["status"] == "evaluated":
            for trial in row["trials"]:
                f = trial["feedback"]
                counts["success"] += int(f["outcome"] == "success")
                counts.update(f["diagnosis"]["reached"])
        for key in best:
            best[key] = max(best[key], counts[key])
        slot = row["slot"]
        yield {
            "study": experiment,
            "task": job["task"],
            "seed": job["seed"],
            "slot": slot,
            "assigned": slot * batch,
            "status": row["status"],
            "parent": row["parent"],
            "operation": row["operation"],
            "phase": row.get("edit", {}).get("allowed"),
            "eligible": int(slot in eligible),
            "flag": int(eligible[slot])
            if slot in eligible and job["task"] != sim.ASSEMBLY
            else None,
            **{key: counts[key] for key in best},
            **{"best_" + key: n / batch for key, n in best.items()},
        }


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
    prefix, stage = _STAGES[job["task"]]
    clearance = job["task"] != sim.ASSEMBLY
    milestones = job["milestones"]
    # Jaw error is only logged without a retained pose. Never impute it on successes.
    angles = [
        d["jaw_angle_deg"]
        for r in history
        if r["operation"] == "initialize"
        for trial in r["trials"]
        if (d := trial["feedback"]["diagnosis"])["first"] == "grasp" and "jaw_angle_deg" in d
    ]
    return {
        "study": experiment,
        "task": job["task"],
        "seed": job["seed"],
        "proposals": len(history),
        "invalid": usage["invalid"],
        "failed": job["statuses"].count("failed"),
        "duplicates": usage["duplicates"],
        "restricted": len(restricted),
        "invalid_restricted": sum(r["status"] == "invalid" for r in restricted),
        "retries": sum(r["operation"] == "repair" for r in history),
        "assigned": usage["charged_search"],
        "attempted": usage["search_calls"],
        "executed": len(trials),
        "interrupted": job["statuses"].count("interrupted"),
        "unscored_trials": sum(len(r["trials"]) for r in history if r["status"] == "interrupted"),
        "near": milestones.get(prefix + "near", 0),
        "grasped": milestones.get(prefix + "grasped", 0),
        "lifted": milestones.get(prefix + "lifted", 0),
        "founder_grasp_angles": len(angles),
        "founder_angles_over_45": sum(a > 45 for a in angles),
        "stage": stage,
        "stage_count": milestones.get(stage, 0),
        "called_place": sum(d.get("driver_steps", {}).get("place", 0) > 0 for d in diagnoses),
        "observer_place": sum("place" in d["reached"] for d in diagnoses),
        "place_failure": sum(d["first"] == "place" for d in diagnoses),
        "stable_place_failures": sum(
            bool(d.get("stable")) for d in diagnoses if d["first"] == "place"
        ),
        "votes": sum(
            bool(d.get("stable")) and d.get("clearance", {}).get("result") == "redirect"
            for d in diagnoses
            if d["first"] == "place"
        )
        if clearance
        else None,
        "qualifying_candidates": sum(r["phase"] == "place" for r in candidates),
        "fresh": len(decisions),
        "eligible": sum(d["eligible"] for d in decisions),
        "flags": sum(d["flagged"] for d in decisions) if clearance else None,
        "first_parent": first["parent"] if first else None,
        "first_flag": int(first["flagged"]) if first and clearance else None,
        "search_successes": sum(r["successes"] for r in history),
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


def _sensitivity(rows):
    """Keep the repeated-decision estimand while omitting one whole search at a time."""
    flagged = sum(r["flags"] for r in rows)
    eligible = sum(r["eligible"] for r in rows)
    return {
        str(r["seed"]): (flagged - r["flags"]) / (eligible - r["eligible"])
        if eligible > r["eligible"]
        else None
        for r in rows
    }


def project(rows, searches):
    """Pilot plug-in forecast under independent draws, including zero-yield searches."""
    if not rows or searches < 1 or len({(r["study"], r["task"]) for r in rows}) != 1:
        raise ValueError("Choose one task and sampling version and a positive search count")
    if any(row["flags"] is None for row in rows):
        raise ValueError("Task has no clearance intervention")
    flagged = sum(r["first_flag"] == 1 for r in rows) / len(rows)
    other = sum(r["first_flag"] == 0 for r in rows) / len(rows)
    empty = sum(r["first_flag"] is None for r in rows) / len(rows)
    # Cap each count at two. This avoids an independence assumption between the
    # two mutually exclusive outcomes within a single search.
    mass = Counter({(0, 0): 1.0})
    for _ in range(searches):
        changes = Counter()
        for (f, u), p in mass.items():
            changes[f, u] += p * empty
            changes[min(2, f + 1), u] += p * flagged
            changes[f, min(2, u + 1)] += p * other
        mass = changes
    return {
        "new_searches": searches,
        "expected_flagged": searches * flagged,
        "expected_unflagged": searches * other,
        "one_each": sum(p for (f, u), p in mass.items() if f and u),
        "two_each": mass[2, 2],
    }


def _task(root, name, task, jobs, curves):
    cohort = parents.collect(root, task, allow_interrupted=True)
    first = {s["job"]: s["first"] for s in cohort["searches"]}
    rows = [_row(root, name, j, first[j["key"]]) for j in jobs]
    edits, checks = Counter(), Counter()
    events = Counter()
    for job in jobs:
        events.update(job["milestones"])
        edits.update(d["phase"] or "unrestricted" for d in job["decisions"])
        history = logs.read(root / "searches" / job["key"] / "checkpoint.json")["history"]
        if curves is not None:
            curves.extend(_curve(name, job, history))
        for row in history:
            for trial in row["trials"]:
                d = trial["feedback"]["diagnosis"]
                if d["first"] == "place":
                    checks[d.get("clearance", {}).get("result", "unknown")] += 1
    clearance = task != sim.ASSEMBLY
    return {
        "task": task,
        **(
            {"reset_turns_deg": _peg_rotations(root / "searches" / jobs[0]["key"])}
            if task == sim.PEG
            else {}
        ),
        "search_milestones": dict(events),
        "fresh_phases": dict(edits),
        "search_trial_checks": dict(checks) if clearance else None,
        "decisions": cohort["summary"]["all_decisions"] if clearance else None,
        "flag_rate_without_search": _sensitivity(rows) if clearance else None,
        "first": cohort["summary"]["first_eligible"] if clearance else None,
    }, rows


def study(root, *, curves=None):
    manifest, result = records.results(root)
    spec = manifest["spec"]
    if spec["methods"] != ["phase"] or not set(spec["tasks"]) <= _STAGES.keys():
        raise ValueError("Expected a phase-only hard-task pilot")
    by_task, rows = {}, []
    for task in sorted(spec["tasks"]):
        jobs = [job for job in result["jobs"] if job["task"] == task]
        by_task[task], part = _task(root, spec["id"], task, jobs, curves)
        rows.extend(part)
    return {
        "id": spec["id"],
        "revision": manifest["git"]["commit"],
        "active_s": result["active_s"],
        "partial_time": result["partial_time"],
        "replayable": result["replayable"],
        "usage": result["usage"],
        **(next(iter(by_task.values())) if len(by_task) == 1 else {"tasks": by_task}),
        "rows": rows,
    }


def read(archive, *, curves=None):
    with tempfile.TemporaryDirectory() as path:
        root = Path(path) / "study"
        evidence.unpack(archive, root)
        return study(root, curves=curves)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+")
    parser.add_argument("--csv", type=Path, help="write one row per search, keeping zero yields")
    parser.add_argument("--curves", type=Path, help="write outcomes and cumulative maxima by slot")
    parser.add_argument(
        "--project",
        type=int,
        help="project first-parent counts in N new searches for each task separately",
    )
    args = parser.parse_args()
    curves = []
    studies = [read(archive, curves=curves) for archive in args.archives]
    if args.project is not None:
        for s in studies:
            for name, summary in s.get("tasks", {s.get("task"): s}).items():
                if summary["first"] is not None:
                    summary["projection"] = project(
                        [r for r in s["rows"] if r["task"] == name], args.project
                    )
    if len({s["id"] for s in studies}) != len(studies):
        raise ValueError("Each study may appear only once")
    for output, rows in (
        (args.csv, [r for s in studies for r in s["rows"]]),
        (args.curves, curves),
    ):
        if not output:
            continue
        with output.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(studies, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
