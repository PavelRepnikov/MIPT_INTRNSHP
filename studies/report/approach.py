"""Private mechanics recorded only during the post-study replay of peg programs."""

import json
import math
from statistics import median

import numpy as np

from benchmarks.repair_pilot import ContactAudit
from evaluator import simulator as sim
from search import evaluation, logs


def gap_mm(head, radius):
    """Distance to the success set of ManiSkill 3.0.1 PegInsertionSide-v1."""
    x, y, z = np.asarray(head, dtype=np.float64)
    if not np.isfinite((x, y, z, radius)).all() or radius <= 0:
        raise ValueError("Invalid peg measurement")
    return 1e3 * math.hypot(
        max(0.0, -0.015 - x),
        max(0.0, abs(y) - radius),
        max(0.0, abs(z) - radius),
    )


class PegReplay(ContactAudit):
    """Observes the evaluator side of a replay. Never pass private data to the worker."""

    def reset(self, **kwargs):
        self.nearest = math.inf
        self.closest_step = None
        return super().reset(**kwargs)

    def step(self, action):
        result = super().step(action)
        info = result[-1]
        radius = self.unwrapped.box_hole_radii.item()
        gap = gap_mm(sim.array(info["peg_head_pos_at_hole"])[0], radius)
        if bool(info["success"].item()) != (gap == 0):
            raise ValueError("Geometric diagnostic disagrees with native predicate")
        if gap < self.nearest:
            self.nearest = gap
            self.closest_step = self.tick
        return result

    def measurement(self, job, index, episode):
        if self.tick != len(episode["actions"]):
            raise ValueError("Measurement and action counts differ")
        return {
            "job": job,
            "index": index,
            "scene": episode["seed"],
            "steps": self.tick,
            "outcome": episode["outcome"],
            "nearest_mm": round(self.nearest, 2) if self.tick else None,
            "closest_step": self.closest_step,
            "camera_contact": int(any("camera_link" in k for k in self.touches)),
            "finger_contact": int(any("finger" in k for k in self.touches)),
        }


def _comparison(assigned, matched, phase):
    group = [r for r in assigned if r["phase"] == phase]
    pairs = [(r, parent) for r, parent in matched if r["phase"] == phase]
    distances = [r["nearest_mm"] for r, _ in pairs]
    stats = {
        "assigned": len(group),
        "executed": sum(r["executed"] for r in group),
        "complete_pairs": len(pairs),
        "median_mm": round(median(distances), 3) if distances else None,
        "camera_contact": sum(r["camera_contact"] for r, _ in pairs),
        "finger_contact": sum(r["finger_contact"] for r, _ in pairs),
    }
    if phase != "parent":
        changes = [r["nearest_mm"] - p["nearest_mm"] for r, p in pairs]
        stats.update(
            closer=sum(delta < 0 for delta in changes),
            unchanged=sum(delta == 0 for delta in changes),
            farther=sum(delta > 0 for delta in changes),
            median_change_mm=round(median(changes), 3) if changes else None,
        )
    return stats


def _group(assigned, measurements):
    """Condition diagnostic comparisons on complete parent and child trajectories."""
    matched = []
    usable = {}
    for trial in assigned:
        key = trial["job"], trial["index"], trial["scene"]
        if trial["status"] != "evaluated" or trial["outcome"] in evaluation.ERRORS:
            continue
        r = measurements[key]
        if r["nearest_mm"] is None:
            raise ValueError("Completed trajectory has no approach measurement")
        usable[key] = {**r, "phase": trial["phase"]}
    for (job, _, scene), row in usable.items():
        anchor = usable.get((job, 0, scene))
        if anchor:
            matched.append((row, anchor))
    return {arm: _comparison(assigned, matched, arm) for arm in ("parent", "grasp", "place")}


def summarize(trials, observations):
    """Tie measurements to their original executed trials without imputing skipped edits."""
    expected = {(t["job"], t["index"], t["scene"]): t for t in trials if t["executed"]}
    table = {(r["job"], r["index"], r["scene"]): r for r in observations}
    if expected.keys() != table.keys() or len(table) != len(observations):
        raise ValueError("Measurements must cover every executed trial exactly once")
    for key, row in table.items():
        t = expected[key]
        d = row["nearest_mm"]
        step = row["closest_step"]
        if (
            row["steps"] != t["steps"]
            or row["outcome"] != t["outcome"]
            or (not row["steps"] and (d is not None or step is not None))
            or (row["steps"] and (d is None or step is None or not 1 <= step <= row["steps"]))
            or (d is not None and (d < 0 or not math.isfinite(d) or d != round(d, 2)))
            or (t["success"] and d != 0)
            or any(row[k] not in (0, 1) for k in ("camera_contact", "finger_contact"))
        ):
            raise ValueError("Approach measurement disagrees with episode")
    return {
        label: _group([t for t in trials if t["flagged"] == flag], table)
        for label, flag in (("flagged", 1), ("unflagged", 0))
    }


def record(summary, trials, observations):
    return {
        "design_sha256": summary["design_sha256"],
        "trial_sha256": logs.digest(trials),
        "groups": summarize(trials, observations),
        "observations": observations,
    }


def verify(path, summary, trials):
    saved = logs.read(path)
    if saved != record(summary, trials, saved["observations"]):
        raise ValueError("Recorded approach diagnostics differ from the study")
    return saved


def save(path, result):
    with path.open("x") as stream:
        json.dump({**result, "checksum": logs.digest(result)}, stream, indent=2, allow_nan=False)
        stream.write("\n")
