"""Private labels and episode-level comparisons for the post hoc movement check."""

from collections import Counter
from statistics import median

from . import advance_signal as signal
from .check import require


def entrance(row, tick, points):
    """Measure advance beginning at the first state satisfying the entrance milestone."""
    steps = int(row["steps"])
    require(0 < tick <= steps <= 100 and len(points) == steps + 1, "entry state")
    advance = max(p[0] for p in points[tick:]) - points[tick][0]
    return {
        **{k: row[k] for k in ("job", "arm", "rep", "scene", "outcome", "steps", "trace")},
        "entry_tick": tick,
        "remaining_horizon": 100 - tick,
        "further_commands": steps - tick,
        "gap_at_entry_mm": round(max(0.0, -15.0 - points[tick][0]), 6),
        "max_advance_mm": round(advance, 6),
        "closest_gap_mm": row["gap_mm"],
    }


def describe(entries):
    failures = [r for r in entries if r["outcome"] != "success"]
    early = [r for r in failures if r["remaining_horizon"] >= 10]
    wins = [r for r in entries if r["outcome"] == "success"]

    def group(rows):
        return {
            "n": len(rows),
            "within_5_mm_advance": sum(r["max_advance_mm"] <= 5 for r in rows),
            "median": {
                k: median(float(r[k]) for r in rows) if rows else None
                for k in (
                    "entry_tick",
                    "remaining_horizon",
                    "further_commands",
                    "gap_at_entry_mm",
                    "max_advance_mm",
                    "closest_gap_mm",
                )
            },
        }

    return {
        "failures": group(failures),
        "at_least_ten_left": group(early),
        "successes": group(wins),
    }


def physical(data, actions):
    """Classify each possible start independently of the observer's choices."""
    points = data["tip"]
    require(len(points) == len(actions) + 1 and data["radius"] > 0, "reference trajectory")
    efforts = signal.forward(actions, data["axis"])
    marks = []
    for i, point in enumerate(points[: -signal.WINDOW]):
        stop = i + signal.WINDOW
        distance = max(p[0] for p in points[i : stop + 1]) - point[0]
        if not signal.near(point, data["radius"]):
            result = "vicinity"
        elif sum(efforts[i:stop]) < 3:
            result = "command"
        elif distance > 5:
            result = "progress"
        else:
            result = "match"
        marks.append((result, distance))
    return marks


def compare(row, public, reference, actions):
    alerts = signal.alerts(public, actions)
    marks = physical(reference, actions)
    positive = {i for i, (state, _) in enumerate(marks) if state == "match"}
    for kind, events in alerts.items():
        first = min(events, default=None)
        result, excursion = marks[first] if first is not None else ("unflagged", None)
        estimate, movement = events[first] if first is not None else (None, None)
        yield {
            "policy": row["policy"],
            "scene": row["scene"],
            "outcome": row["outcome"],
            "rule": kind,
            "first_physical": min(positive, default=None),
            "first_start": first,
            "first_available": first + signal.WINDOW if first is not None else None,
            "estimate": estimate,
            "first_result": result,
            "any_match": bool(positive.intersection(events)),
            "tool_mm": movement,
            "tip_mm": excursion,
            "discrepancy_mm": abs(movement - excursion) if movement is not None else None,
        }


def summarize(rows):
    n = len(rows)
    require(n and len({(r["policy"], r["scene"]) for r in rows}) == n, "unique motion cases")
    candidates = [r for r in rows if r["first_start"] is not None]
    count = len(candidates)
    by_source = Counter(r["policy"] for r in candidates)
    matches = sum(r["first_result"] == "match" for r in candidates)
    available = sum(r["first_physical"] is not None for r in rows)
    return {
        "episodes": n,
        "flagged": count,
        "physical": available,
        "first_matches": matches,
        "precision": matches / count if count else None,
        "coverage": matches / available if available else None,
        "any_matches": sum(r["any_match"] for r in rows),
        "flagged_successes": sum(r["outcome"] == "success" for r in candidates),
        "first_results": dict(Counter(r["first_result"] for r in rows)),
        "estimates": dict(Counter(r["estimate"] for r in candidates)),
        "sources_flagged": len(by_source),
        "sources_physical": len({r["policy"] for r in rows if r["first_physical"] is not None}),
        "top": [{"policy": k, "flags": v} for k, v in by_source.most_common(5)],
        "median_absolute_difference_mm": median(r["discrepancy_mm"] for r in candidates)
        if count
        else None,
    }
