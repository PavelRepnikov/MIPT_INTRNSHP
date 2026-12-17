"""Cross-check public motion and private comparison tables without raw episodes."""

from collections import defaultdict
from itertools import product

from . import advance_scores, advance_signal, audit_tables, check, geometry
from .check import require


def verify(root):
    folder = root / "progress/results"
    summary = audit_tables.summary(root / "progress")
    positions = geometry.load(root / "geometry")
    assessment = {
        (r["job"], r["scene"])
        for r in check.read(root / "results/trials.csv")
        if r["entered"] == "True"
    }
    details = {
        (r["job"], r["scene"]): r
        for r in check.read(root / "geometry/results/episodes.csv")
        if r["stage"] == "assessment"
    }
    entries = []
    for row in check.read(folder / "entrances.csv"):
        key = row["job"], row["scene"]
        require(key in assessment, "entrance coverage")
        assessment.remove(key)
        source = details[key]
        derived = advance_scores.entrance(
            source, int(row["entry_tick"]), positions[source["trace"]]["tip"]
        )
        require({k: str(v) for k, v in derived.items()} == row, "advance after entrance")
        entries.append(derived)
    require(
        not assessment and summary["assessment"] == advance_scores.describe(entries),
        "entrance summary",
    )

    trials = {
        (r["policy"], r["scene"]): r for r in check.read(root / "deployment/results/trials.csv")
    }
    require(len(trials) == summary["replayed"] == 9984, "deployment trajectories")
    require(
        sum(int(r["steps"]) for r in trials.values()) == summary["commands"], "deployment commands"
    )
    remaining = set(product(trials, advance_signal.RULES))
    groups = defaultdict(list)
    truth = {}
    for row in check.read(folder / "intervals.csv"):
        key = row["policy"], row["scene"]
        require((key, row["rule"]) in remaining, "unique measurement per program and rule")
        remaining.remove((key, row["rule"]))
        require(trials[key]["outcome"] == row["outcome"], "deployment outcome")
        for field in ("first_start", "first_physical", "first_available"):
            row[field] = check.optional(row[field])
        for field in ("tool_mm", "tip_mm", "discrepancy_mm"):
            row[field] = float(row[field]) if row[field] else None
        first = row["first_start"]
        event = row["first_physical"]
        require(truth.setdefault(key, event) == event, "common physical outcome")
        require(row["any_match"] in ("True", "False"), "paired interval")
        row["any_match"] = row["any_match"] == "True"
        length = int(trials[key]["steps"])
        if event is not None:
            require(0 <= event <= length - advance_signal.WINDOW, "reference window")
        if first is None:
            require(
                row["first_result"] == "unflagged"
                and not row["any_match"]
                and not row["estimate"]
                and all(
                    row[k] is None
                    for k in ("first_available", "tool_mm", "tip_mm", "discrepancy_mm")
                ),
                "unflagged case",
            )
        else:
            require(
                first >= 0
                and first + advance_signal.WINDOW == row["first_available"] <= length
                and row["first_result"] in ("match", "vicinity", "command", "progress")
                and row["discrepancy_mm"] == abs(row["tool_mm"] - row["tip_mm"]),
                "public interval",
            )
            require(row["rule"] == "without_progress" or row["tool_mm"] <= 5, "movement threshold")
            if row["first_result"] == "match":
                require(
                    event is not None
                    and event <= first
                    and row["any_match"]
                    and row["tip_mm"] <= 5,
                    "match",
                )
            if row["any_match"]:
                require(event is not None, "physical event")
        groups[row["rule"]].append(row)
    require(not remaining, "complete motion table")
    for rule, rows in groups.items():
        require(advance_scores.summarize(rows) == summary["rules"][rule], "episode-level metrics")
    return {"entrance_cases": len(entries), "motion_replays": len(trials)}
