"""Prespecified paired counts. Standard Python only, no simulator or policy execution."""

from collections import Counter
from statistics import NormalDist

WIN = "success"
FAULTS = {"policy_timeout", "policy_error", "invalid_action"}
GAP = "interrupted"
KNOWN = FAULTS | {WIN, "truncated", "step_limit", "terminated", GAP}
STRATA = ("default", "both", "square", "neither")
PRESENT = {"default", "both"}


def require(ok, label):
    if not ok:
        raise ValueError(f"Branch check failed for {label}")


def stratum(target, square):
    if target:
        return "both" if square else "default"
    return "square" if square else "neither"


def wilson(num, den):
    require(0 <= num <= den, "Wilson counts")
    if not den:
        return None
    z = NormalDist().inv_cdf(0.975)
    centre = num + z * z / 2
    radius = z * (num * (1 - num / den) + z * z / 4) ** 0.5
    scale = 100 / (den + z * z)
    return [
        0 if not num else scale * (centre - radius),
        100 if num == den else scale * (centre + radius),
    ]


def motion(a, b):
    return a["outcome"] == b["outcome"] and a["motion"] == b["motion"] and a["outcome"] != GAP


def compare(before, after, *, intervals=False):
    totals = Counter()
    for a, b in zip(before, after, strict=True):
        x, y = a["outcome"], b["outcome"]
        require(x in KNOWN and y in KNOWN, "outcome")
        totals["assigned"] += 1
        if GAP in (x, y):
            totals["incomplete"] += 1
            continue
        same = motion(a, b)
        totals.update(
            observed=1,
            wins=int(y == WIN),
            faults=int(y in FAULTS),
            identical=int(same),
            original_wins=int(x == WIN),
            original_faults=int(x in FAULTS),
            key_errors=int(
                x == "policy_error" and a["exception"] == "KeyError" and str(a["line"]) == "151"
            ),
        )
        if x == WIN:
            totals["kept" if y == WIN else "lost"] += 1
            totals["exact_wins"] += int(same)
        elif y == WIN:
            totals["gained"] += 1
            totals["fault_to_win" if x in FAULTS else "miss_to_win"] += 1
        if x in FAULTS and y not in FAULTS:
            totals["cleared"] += 1
            totals["continued"] += int(
                0 < int(a["steps"]) < int(b["steps"]) and a["motion"] == b["prefix"]
            )
            totals["fault_to_miss"] += int(y != WIN)
        if x not in FAULTS and y in FAULTS:
            totals["new_faults"] += 1
    keys = (
        "assigned",
        "observed",
        "incomplete",
        "wins",
        "faults",
        "identical",
        "original_wins",
        "original_faults",
        "key_errors",
        "kept",
        "lost",
        "exact_wins",
        "gained",
        "fault_to_win",
        "miss_to_win",
        "cleared",
        "continued",
        "fault_to_miss",
        "new_faults",
    )
    out = {k: totals[k] for k in keys}
    enough = not out["incomplete"] and out["original_wins"] and out["original_faults"]
    out["complete_repair"] = not (out["faults"] or out["lost"]) if enough else None
    out["with_conversion"] = (
        (out["complete_repair"] and out["fault_to_win"] > 0) if enough else None
    )
    if intervals:
        for a, b in (
            ("faults", "observed"),
            ("kept", "original_wins"),
            ("fault_to_win", "original_faults"),
        ):
            out[a + "_wilson_95_pct"] = wilson(out[a], out[b])
    return out


def routing(original, edited, guarded, flags):
    counts = Counter()
    for a, b, c, f in zip(original, edited, guarded, flags, strict=True):
        require(f in STRATA, "camera stratum")
        side = "original" if f in PRESENT else "edited"
        expected = a if side == "original" else b
        if GAP in (a["outcome"], b["outcome"], c["outcome"]):
            counts["incomplete"] += 1
            continue
        counts[side] += 1
        counts["matched_" + side] += int(motion(expected, c))
        counts["different_fault_location"] += int(
            (expected["exception"], expected["line"]) != (c["exception"], c["line"])
        )
        counts["prevented_loss"] += int(
            a["outcome"] == WIN and b["outcome"] != WIN and c["outcome"] == WIN
        )
        counts["blocked_gain"] += int(
            a["outcome"] != WIN and b["outcome"] == WIN and c["outcome"] != WIN
        )
    return {
        k: counts[k]
        for k in (
            "original",
            "matched_original",
            "edited",
            "matched_edited",
            "different_fault_location",
            "incomplete",
            "prevented_loss",
            "blocked_gain",
        )
    }


def fixed(panels, flags):
    old = panels["parent"]
    require(len(old) == len(flags), "panel length")
    routes = routing(old, panels["open"], panels["guard"], flags)
    rows = {role: compare(old, trial, intervals=True) for role, trial in panels.items()}
    row = rows["guard"]
    enough = not routes["incomplete"] and row["original_wins"] and row["key_errors"]
    matched = routes["matched_original"] + routes["matched_edited"] == len(old)
    passed = row["with_conversion"] and row["exact_wins"] == row["original_wins"] and matched

    def group(values, tag):
        return [v for v, f in zip(values, flags, strict=True) if f == tag]

    strata = {
        f: {role: compare(group(old, f), group(trial, f)) for role, trial in panels.items()}
        for f in STRATA
    }
    return {
        "skill_preserving_recovery": bool(passed) if enough else None,
        "complete_repair": row["complete_repair"] if enough else None,
        "programs": rows,
        "routing": routes,
        "strata": strata,
    }


def fixed_examples(panels):
    picks = dict.fromkeys(("recovery", "protected", "blocked", "miss"))
    for i, (a, b, c) in enumerate(
        zip(panels["parent"], panels["open"], panels["guard"], strict=True), 1
    ):
        x, y, z = a["outcome"], b["outcome"], c["outcome"]
        if GAP in (x, y, z):
            continue
        if x in FAULTS and z == WIN and not picks["recovery"]:
            picks["recovery"] = i
        if x == WIN and y != WIN and z == WIN and not picks["protected"]:
            picks["protected"] = i
        if x != WIN and y == WIN and z != WIN and not picks["blocked"]:
            picks["blocked"] = i
        if x in FAULTS and z not in FAULTS and z != WIN and not picks["miss"]:
            picks["miss"] = i
    return picks
