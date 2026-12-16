"""Join the paired placement requests to motion, diagnostic wins and code ancestry."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .check import HERE, optional, read, require


def edits(slots, first, choices, runs, motions, programs):
    branch = {r["job"]: r for r in first}
    selected = {r["job"]: r for r in choices}
    results = {r["job"]: r for r in runs}
    traces = defaultdict(list)
    for r in motions:
        traces[r["job"], r["slot"]].append(r)
    scores = {(r["job"], r["slot"]): r for r in programs}
    pairs = defaultdict(set)
    for row in slots:
        if row["placement"] != "True":
            continue
        job, slot = row["job"], row["slot"]
        divergence = branch[job]
        first_matched = divergence["difference"] == "paragraph" and divergence["first"] == slot
        if first_matched:
            pairs[row["rep"]].add(row["arm"])
        run, path = results[job], selected[job]
        measured = int(row["observations"]) > 0
        changed = [t for t in traces[job, slot] if t["changed_from_placement"] == "True"]
        require(len(changed) == int(row["changed"]), "change count")
        lifts = sum(r["before_lift"] == r["after_lift"] == "True" for r in changed)
        record = scores.get((job, slot), {})
        require(bool(record) == (row["status"] == "evaluated"), "diagnostic eligibility")
        if record:
            require(record["full"] == row["policy"], "diagnostic source")
        before = scores.get((job, row["anchor"]), {})
        yield {
            "arm": row["arm"],
            "rep": int(row["rep"]),
            "job": job,
            "slot": int(slot),
            "anchor": int(row["anchor"]),
            "first_matched": first_matched,
            "paragraph": row["added"] == "True",
            "readings": int(row["observations"]),
            "signal": measured,
            "status": row["status"],
            "eligible": bool(record),
            "introduced": row["new_tracker"] == "True",
            "tracker_calls": int(row["tracker_calls"]),
            "motion": bool(changed),
            "changed_commands": len(changed),
            "motion_with_lift": bool(lifts),
            "lift_preserved_on_changed": lifts,
            "lost_lift": int(row["lost_lift"]),
            "gains": int(row["gains"]),
            "losses": int(row["losses"]),
            "net_gain": int(row["gains"]) > int(row["losses"]),
            "retained": row["retained"] == "True",
            "leader": record.get("candidate") == "True",
            "ancestor": slot in path["path"].split(),
            "writer": slot == path["writer"],
            "selected": slot == run["slot"],
            "positive_validation": slot == run["slot"] and int(run["validation"]) > 0,
            "positive_assessment": slot == run["slot"] and int(run["wins"]) > 0,
            "positive_both": slot == run["slot"]
            and min(int(run["wins"]), int(run["validation"])) > 0,
            "assessment_wins": int(run["wins"]) if slot == run["slot"] else None,
            "parent_diagnostic": optional(before.get("full_native")),
            "diagnostic": optional(record.get("full_native")),
            "hidden": optional(record.get("hidden_native")),
            "camera_net": optional(record.get("net")),
            "any_win": int(record.get("full_native", 0)) > 0,
            "five_wins": int(record.get("full_native", 0)) >= 5,
            "useful": record.get("useful") == "True",
        }
    expected = {r["rep"] for r in first if r["difference"] == "paragraph"}
    require(
        set(pairs) == expected and all(v == {"phase", "wrist"} for v in pairs.values()),
        "paired opportunities",
    )


def summarize(items):
    keys = (
        "signal",
        "eligible",
        "introduced",
        "motion",
        "motion_with_lift",
        "net_gain",
        "retained",
        "leader",
        "ancestor",
        "writer",
        "selected",
        "positive_validation",
        "positive_assessment",
        "positive_both",
        "any_win",
        "five_wins",
        "useful",
    )
    result = {"all": len(items), "jobs": len({r["job"] for r in items})}
    for key in keys:
        positives = [r for r in items if r[key]]
        result[key] = {"slots": len(positives), "jobs": len({r["job"] for r in positives})}
    return result


def comparisons(rows):
    first = {(r["rep"], r["arm"]): r for r in rows if r["first_matched"]}
    reps = sorted({rep for rep, _ in first})
    pairs = [(first[i, "wrist"], first[i, "phase"]) for i in reps]
    counts = {}
    for key in (
        "eligible",
        "motion",
        "motion_with_lift",
        "net_gain",
        "introduced",
        "retained",
        "selected",
        "writer",
        "any_win",
        "five_wins",
        "useful",
    ):
        counts[key] = {
            "both": sum(w[key] and b[key] for w, b in pairs),
            "wrist_only": sum(w[key] and not b[key] for w, b in pairs),
            "phase_only": sum(b[key] and not w[key] for w, b in pairs),
            "neither": sum(not w[key] and not b[key] for w, b in pairs),
        }
    return {"pairs": len(pairs), "comparisons": counts}


def derive(root=HERE):
    primary = root / "results"
    detail = root / "detail" / "results"
    archive = root / "archive" / "results" / "programs.csv"
    movements = primary / "motions.csv"
    rows = list(
        edits(
            read(primary / "slots.csv"),
            read(detail / "first.csv"),
            read(detail / "paths.csv"),
            read(primary / "runs.csv"),
            read(movements) if movements.exists() else [],
            read(archive) if archive.exists() else [],
        )
    )
    summary = comparisons(rows)
    for arm in ("wrist", "phase"):
        group = [r for r in rows if r["arm"] == arm]
        summary[arm] = {
            "all": summarize(group),
            "first": summarize([r for r in group if r["first_matched"]]),
            "remaining": summarize([r for r in group if not r["first_matched"]]),
        }
    return rows, summary


def export(root, out):
    rows, summary = derive(root)
    out.mkdir(parents=True)
    if rows:
        with (out / "edits.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(len(rows), "placement requests,", summary["pairs"], "matched first changes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "mechanism" / "results")
    args = parser.parse_args()
    export(HERE, args.out)


if __name__ == "__main__":
    main()
