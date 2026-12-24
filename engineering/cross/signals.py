"""Observe the public motion. The optimizer sees a restricted summary per rollout.

This module consumes joint readings, permitted landmark fits and the native
end result. Private milestone data never enter the search.
"""

from dataclasses import dataclass

import numpy as np

from evaluator import robot

from . import motion
from .program import check, spec

FAILURES = ("unseen", "reach", "pinch", "lift", "carry", "align", "insert", "release")
FAULTS = ("invalid_action", "policy_timeout", "policy_error")


@dataclass(frozen=True)
class Feedback:
    win: bool
    fault: bool
    operation: int
    failure: str
    limit: bool
    progress: int

    def __post_init__(self):
        check(
            type(self.win) is bool and type(self.fault) is bool and type(self.limit) is bool,
            "flags",
        )
        check(not (self.win and self.fault), "outcome flags")
        check(self.failure in FAILURES + ("solved", "fault"), "diagnosis")
        check(
            self.win == (self.failure == "solved") and self.fault == (self.failure == "fault"),
            "diagnosis flags",
        )
        check(type(self.operation) is int and self.operation in (0, 1), "scope")
        check(type(self.progress) is int and 0 <= self.progress <= 1000, "progress")
        check(self.win == (self.progress == 1000), "progress endpoint")


def sample(arm, obs, state):
    """Residuals at the end of one phase, in mm and degrees."""
    hand = arm.fk(obs.qpos)
    q = obs.qpos[:7]
    margin = np.minimum(q - robot._LOW, robot._HIGH - q)
    end = state["end"]
    error = motion.axes(state["plan"]["normal"]).T @ (hand[:3, 3] - end[:3, 3])
    return {
        "gap": round(float(obs.qpos[7:].sum()) * 1000, 3),
        "delta": np.round(error * 1000, 3).tolist(),
        "deg": round(float(np.degrees(motion.angle(end[:3, :3].T @ hand[:3, :3]))), 3),
        "min_rad": round(float(np.min(margin)), 4),
        "joint": int(np.argmin(margin)) + 1,
    }


def attachment(arm, obs, part, view, plan):
    """Positive visible evidence that the first piece is near its intended seat."""
    if part == "insert":
        seen = arm.landmarks(obs, "insert")
        if seen is None:
            return None
        return bool(np.linalg.norm(seen["pose"][:3, 3] - plan["goal"][:3, 3]) < 0.025)
    if part == "frame":
        return True if arm.hook(obs, view["base"][:3, 3]) is not None else None
    return None


class Observer:
    """Mirror the fixed numeric compiler and check its actions against the worker.

    Candidate Python is never sent back from the worker or evaluated here.
    """

    def __init__(self, task, genes, calibration=True):
        self.parts, self.mode = spec(task)
        self.genes = genes
        self.calibration = calibration
        self.arm = robot.OSC if self.mode == "osc" else robot.MANISKILL
        self.state = {}
        self.readings = [{} for _ in self.parts]
        self.actions = []

    def __call__(self, obs):
        s = self.state
        if s.get("plan") is not None and s["stage"] != "observe":
            index = s["index"]
            phase = s["stage"]
            if s["within"] + 1 == motion.DURATIONS[self.mode][motion.STEPS.index(phase)]:
                samples = self.readings[index]
                samples[phase] = sample(self.arm, obs, s)
                if phase == "park" and index + 1 < len(self.parts):
                    samples["visible"] = attachment(
                        self.arm, obs, self.parts[index], s["view"], s["plan"]
                    )
        cmd = motion.motion(self.arm, obs, s, self.parts, self.mode, self.genes, self.calibration)
        self.actions.append(cmd)
        if s["stage"] == "observe" and s["within"] + 1 == motion.DURATIONS[self.mode][0]:
            p = s["plan"]
            if p is not None:
                self.readings[s["index"]].update(
                    width=round(float(p["width"]) * 1000, 3),
                    goal=p["index"],
                    side=p["side"],
                    object_mm=np.round(p["object"][:3, 3] * 1000, 3).tolist(),
                    pick_mm=np.round(p["pick"][:3, 3] * 1000, 3).tolist(),
                )

    def verify(self, actions):
        check(len(self.actions) == len(actions) + 1, "observation count")
        check(
            not actions or np.array_equal(np.asarray(self.actions[:-1], dtype=np.float32), actions),
            "reconstructed public actions",
        )


def distance(sample):
    return float(np.linalg.norm(sample["delta"]))


def failed(samples):
    """Return a progress proxy. Command tracking alone cannot prove assembly."""
    if not samples or "reach" not in samples:
        return "unseen", 0
    reach = samples["reach"]
    if distance(reach) > 18 or reach["deg"] > 12:
        return "reach", 1 / (1 + distance(reach) / 30 + reach["deg"] / 30)
    width = samples["width"]

    def held(row):
        return max(4.0, 0.35 * width) <= row["gap"] <= min(79.0, 1.65 * width + 2)

    if not held(samples["close"]):
        return "pinch", 1 / (1 + abs(samples["close"]["gap"] - width) / 15)
    if not held(samples["lift"]) or distance(samples["lift"]) > 55:
        return "lift", 1 / (
            1 + abs(samples["lift"]["gap"] - width) / 12 + distance(samples["lift"]) / 35
        )
    if not held(samples["carry"]):
        return "carry", 1 / (1 + abs(samples["carry"]["gap"] - width) / 12)
    align = samples["align"]
    error = distance(align) + 2 * align["deg"]
    if error > 16 or not held(align):
        return "align", 1 / (1 + error / 20 + abs(align["gap"] - width) / 12)
    rest = samples["rest"]
    residual = distance(rest) + 2 * rest["deg"] + abs(rest["gap"] - width)
    if residual > 14 or not held(rest) or samples.get("visible") is False:
        return "insert", 1 / (1 + residual / 16)
    return "release", 1 / (1 + residual / 8 + error / 8)


def feedback(readings, outcome):
    """Native success always wins. On failures, identify the first suspect operation."""
    k = len(readings)
    if outcome == "success":
        return Feedback(True, False, k - 1, "solved", False, 1000)
    if outcome in FAULTS:
        return Feedback(False, True, 0, "fault", False, 0)
    check(outcome in ("step_limit", "truncated", "terminated"), "reported outcome")
    for i, series in enumerate(readings):
        problem, closeness = failed(series)
        if i + 1 < k and (series.get("visible") is True or problem == "release"):
            continue
        prior = readings[i - 1] if i else {}
        nearby = [
            series[p] for p in ("reach", "close", "lift", "carry", "align", "rest") if p in series
        ]
        if i and problem in ("unseen", "reach", "pinch"):
            nearby += [prior[p] for p in ("retreat", "park") if p in prior]
        limit = any(r["min_rad"] < 0.06 for r in nearby)
        level = (i + (FAILURES.index(problem) + closeness * 0.9) / len(FAILURES)) / k
        return Feedback(False, False, i, problem, limit, round(1000 * level))
    raise RuntimeError("No diagnosis")
