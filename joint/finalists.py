"""Exploratory mechanics of the validation winners, after the equal-budget test.

Keep the search-group and layout coordinates on every row. The same layout
appears in all ten groups. The evaluator's private forces and tip coordinates
are never sent to any controller or used to select a winner.
"""

from collections import defaultdict
from statistics import median

from evaluator import protocol, robot
from search import logs

from . import diagnose, summary
from .policy import require


def screening(root, plan, groups):
    """Compare exact commands, state hashes and endpoints on each whole screening panel."""
    for i, (spec, group) in enumerate(zip(plan["groups"], groups, strict=True), 1):
        require(spec["seed"] == group["seed"], "screening order")
        cache = {}
        for method, result in group["methods"].items():
            motions, outcomes = {}, {}
            for slot, r in enumerate(result["screen"]):
                code = r["policy"]
                if code not in cache:
                    records = [
                        diagnose.trajectory(root / "search", s, code)["episode"]
                        for s in spec["screen"]
                    ]
                    motion = logs.digest(
                        [[e["actions"], e["state_hashes"], e["outcome"]] for e in records]
                    )
                    marks = "".join("W" if e["outcome"] == "success" else "-" for e in records)
                    cache[code] = (motion, marks)
                motion, marks = cache[code]
                require(
                    slot == r["slot"]
                    and marks.count("W") == r["wins"]
                    and len(marks) == r["starts"],
                    "screening results",
                )
                yield {
                    "group": i,
                    "method": method,
                    "slot": slot,
                    "policy": code,
                    "wins": r["wins"],
                    "outcomes": marks,
                    "first_motion": motions.setdefault(motion, slot),
                    "first_pattern": outcomes.setdefault(marks, slot),
                }


def grasp(half_mm, settings):
    """Rearward target in the camera's peg frame, before any error or slip."""
    if half_mm is None:
        return None
    fraction = settings["rear_pct"] / 100
    return round(min(0.8 * half_mm, max(half_mm * fraction, settings["floor_mm"])), 4)


def observed(folder, scene):
    frame = (folder / "starts" / f"{scene}.bin").read_bytes()
    obs = protocol.decode(frame[96:], False)
    lm = robot.landmarks(obs, "peg")
    return float(lm["half"][0]) * 1000 if lm is not None else None


def attempts(root, plan, groups, final):
    decision = summary.by_search(groups, final)
    folder = root / "assessment"
    for i, scene in enumerate(plan["assessment"][: plan["overlap"]]):
        half = observed(folder, scene)
        trials = {}
        for choice in decision:
            identity = choice["policy"]
            if identity not in trials:
                trials[identity] = diagnose.trajectory(folder, scene, identity)
            result = trials[identity]
            group = choice["group"]
            method = choice["method"]
            counterpart = final["groups"][f"{choice['seed']}/joint"]
            score = final["groups"][f"{choice['seed']}/{method}"]
            joint = trials[counterpart["policy"]]
            details = diagnose.row(result, joint, None, i + 1, method)
            require(
                (details["outcome"] == "success") == (score["outcomes"][i] == "W"),
                "group test outcome",
            )
            yield {
                "group": group,
                "method": method,
                "slot": choice["slot"],
                "layout": i + 1,
                "seed": scene,
                "policy": identity,
                "measured_half_mm": None if half is None else round(half, 4),
                "grasp_target_mm": grasp(half, choice),
                "first_change_from_joint": details["first_difference_from_selected"],
                "joint_won": int(counterpart["outcomes"][i] == "W"),
                **{
                    k: v
                    for k, v in details.items()
                    if k
                    not in ("name", "opening", "layout", "seed", "first_difference_from_selected")
                },
            }


def summarize(records):
    """Use the same observable definitions for every group and each method."""
    buckets = defaultdict(list)
    for r in records:
        buckets[r["group"], r["method"]].append(r)
    result = []
    for (group, method), items in buckets.items():
        require([r["layout"] for r in items] == list(range(1, len(items) + 1)), "layout order")
        misses = [r for r in items if r["category"] != "success"]
        targets = [r["grasp_target_mm"] for r in items if r["grasp_target_mm"] is not None]
        gains = [r for r in misses if r["joint_won"]]
        result.append(
            {
                "group": group,
                "method": method,
                "slot": items[0]["slot"],
                "layouts": len(items),
                "median_grasp_target_mm": round(median(targets), 4) if targets else None,
                "lifted": sum(r["lifted"] is not None for r in items),
                "entered": sum(r["entered"] is not None for r in items),
                "wins": len(items) - len(misses),
                "short": sum(r["category"] == "short" for r in misses),
                "camera_last5_misses": sum(r["camera_last5"] for r in misses),
                "peg_last5_misses": sum(r["peg_last5"] for r in misses),
                "warning": sum(r["eligible_after"] is not None for r in items),
                "joint_gains": len(gains),
                "joint_losses": sum(
                    not r["joint_won"] and r["category"] == "success" for r in items
                ),
                "joint_gains_after_entry": sum(r["category"] == "short" for r in gains),
                "joint_gains_camera_last5": sum(r["camera_last5"] for r in gains),
                "joint_gains_peg_last5": sum(r["peg_last5"] for r in gains),
            }
        )
    return result
