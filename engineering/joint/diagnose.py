"""Post-selection mechanics from archived public resets and private test records.

These summaries remain outside the registered compiler, search and scoring path.
"""

from collections import Counter
from statistics import median

from benchmarks import peg_reobserve
from report.approach import gap_mm
from search import logs

from . import measure, summary
from .policy import require

FAILURE = {
    "fault": "Policy fault",
    "no_grasp": "No grasp recorded",
    "no_lift": "Grasp without lift",
    "no_entry": "Lift without entry",
    "short": "Entry without completion",
    "success": "Insertion",
}


def category(episode):
    status = episode["outcome"]
    if status == "success":
        return "success"
    if status not in ("terminated", "truncated"):
        return "fault"
    flags = episode["milestones"]
    if "entered" in flags:
        return "short"
    if "lifted" in flags:
        return "no_entry"
    return "no_lift" if "grasped" in flags else "no_grasp"


def trajectory(folder, scene, policy):
    path = measure.path(folder, scene, policy)
    packet = logs.read(path)
    require(
        packet["binding"]["scene"] == scene and packet["result"]["policy"] == policy,
        "trajectory key",
    )
    return packet["result"]


def divergence(left, right):
    """One-based command of the first change, also checking the physical prefix."""
    a, b = left["episode"], right["episode"]
    require(
        all(a[k] == b[k] for k in ("seed", "layout_hash", "reset_sensor_hash")), "comparison pair"
    )
    na, nb = len(a["actions"]), len(b["actions"])
    n = next(
        (k for k, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=False)) if x != y),
        min(na, nb),
    )
    same = a["state_hashes"][: n + 1] == b["state_hashes"][: n + 1]
    return (None if n == na == nb else n + 1), same


def row(record, selected, opening, position, label):
    ep = record["episode"]
    flags = ep["milestones"]
    contact = record["contact"]
    gaps = [gap_mm(x, record["radius"]) for x in record["tip"]]
    change, same = divergence(record, selected)
    counts = {}
    for i, part in enumerate(("camera", "peg")):
        values = [p[i] for p in contact]
        counts[f"{part}_peak_n"] = round(max(values, default=0), 4)
        counts[f"{part}_contacts"] = sum(f > 1 for f in values)
        counts[f"{part}_last5"] = int(len(values) >= 5 and min(values[-5:]) > 1)
    return {
        "layout": position,
        "seed": ep["seed"],
        "name": label,
        "opening": opening,
        "steps": len(gaps),
        "outcome": ep["outcome"],
        "category": category(ep),
        **{k: flags.get(k) for k in ("grasped", "lifted", "entered")},
        "first_difference_from_selected": change,
        "same_prefix_state": int(same),
        "eligible_after": record["end"],
        "best_gap_mm": round(min(gaps), 4) if gaps else None,
        "best_command": gaps.index(min(gaps)) + 1 if gaps else None,
        **counts,
    }


def diagnose(root, scenes, policies):
    """Use only the original matched public reference to label opening visibility."""
    folder = root / "assessment"
    for j, scene in enumerate(scenes):
        path = folder / "starts" / f"{scene}.bin"
        available, inferred = peg_reobserve._initial(path, square=True)
        opening = "initial" if available else "lower_edge" if inferred else "missing"
        cache = {}
        for name in summary.LABEL:
            choice = policies[name]
            key = choice["policy"]
            if key not in cache:
                cache[key] = trajectory(folder, scene, key)
            result = cache[key]
            if name == "selected":
                selected = result
            item = row(result, selected, opening, j + 1, name)
            require(
                (item["outcome"] == "success") == (choice["outcomes"][j] == "W"), "receipt outcome"
            )
            yield item


def summarize(rows, recipe):
    results = {}
    for name in summary.LABEL:
        records = [r for r in rows if r["name"] == name]
        failed = [r for r in records if r["category"] != "success"]
        counts = Counter(r["category"] for r in records)
        switched = [r for r in records if r["eligible_after"] is not None]
        first = Counter(r["first_difference_from_selected"] for r in records)
        special = [r for r in failed if r["best_gap_mm"] is not None]
        results[name] = {
            "counts": {k: counts[k] for k in FAILURE},
            "failures": len(failed),
            "camera_last5_misses": sum(r["camera_last5"] for r in failed),
            "peg_last5_misses": sum(r["peg_last5"] for r in failed),
            "warning": len(switched),
            "warning_wins": sum(r["category"] == "success" for r in switched),
            "same_actions": first[None],
            "matched_prefix": sum(r["same_prefix_state"] for r in records),
            "first_changes": {
                str(k): v for k, v in sorted((k, v) for k, v in first.items() if k is not None)
            },
            "median_miss_mm": median(r["best_gap_mm"] for r in special) if special else None,
            "opening": {
                kind: {
                    "wins": sum(
                        r["category"] == "success" for r in records if r["opening"] == kind
                    ),
                    "starts": sum(r["opening"] == kind for r in records),
                }
                for kind in ("initial", "lower_edge", "missing")
            },
        }
    last = 46 + recipe["carry"] + recipe["settle"]
    chosen = [r for r in rows if r["name"] == "selected"]
    without = [r for r in rows if r["name"] == "no_rescue"]
    changes = Counter()
    for a, b in zip(chosen, without, strict=True):
        require(a["seed"] == b["seed"], "ablation order")
        alert = a["eligible_after"]
        changed = b["first_difference_from_selected"]
        if alert is not None:
            changes["on_time" if changed == alert + 1 else "other"] += 1
        elif changed is not None:
            changes["without_alert"] += 1
    return {
        "programs": results,
        "expected_fit_commands": [last - recipe["lead"], last - 2][: recipe["looks"]],
        "expected_ramp_start": last + 2,
        "expected_full_target": last + 1 + recipe["ramp"],
        "recovery_check": dict(changes),
    }
