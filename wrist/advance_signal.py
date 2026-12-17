"""After-the-fact feedback from calibrated images, joints and a controller's own actions.

This module accepts no simulator pose, event, task score or seed.
"""

import math

import numpy as np

from evaluator import robot, vision
from search.repair import peg
from search.repair.tracking import Track

WINDOW = 5
RULES = ("camera", "rigid", "without_progress")


def vector(values):
    return [float(x) for x in values]


def location(goal, point):
    """Tip coordinates in the measured opening frame with X zero at the front face."""
    return vector(1000 * (goal[:3, :3].T @ (point - goal[:3, 3])))


def tips(obs, hand, track, goal):
    if (
        track.grip is None
        or track.finished
        or track.lost
        or not track.lifted
        or track.accepted < 2
        or track.travel < 0.045
        or abs(float(sum(obs.qpos[-2:])) - track.width) > 0.007
    ):
        return None, None
    half = track.scene.parts[0].half

    def leading(pose):
        return location(goal, pose[:3, 3] + pose[:3, 0] * half[0])

    expected = hand @ np.linalg.inv(track.grip)
    fit = vision.track_peg(obs, expected, half)
    return leading(expected), leading(fit) if fit is not None else None


class Observer:
    """Summarize each public frame, including reset, independently of controller internals."""

    def __init__(self):
        self.track = None
        self.goal = None
        self.frames = []

    def observe(self, obs):
        if self.track is None:
            scene = peg.estimate(obs)
            self.track = Track(scene)
            self.goal = scene.goals[0] if scene is not None and scene.goals else None
        if self.goal is None:
            self.frames.append(None)
            return
        hand = robot.fk(obs.qpos)
        self.track.observe(len(self.frames), obs, hand)
        rigid, wrist = tips(obs, hand, self.track, self.goal)
        self.frames.append((location(self.goal, hand[:3, 3])[0], rigid, wrist))

    def readings(self):
        if self.goal is None:
            return {"axis": None, "radius": None, "frames": self.frames}
        half = self.track.scene.parts[0].half
        return {
            "axis": vector(self.goal[:3, 0]),
            "radius": float(1000 * half[1] + 3),
            "frames": self.frames,
        }


def near(tip, radius):
    return tip is not None and -10 <= tip[0] <= 20 and max(abs(tip[1]), abs(tip[2])) <= radius + 10


def forward(actions, axis):
    return [
        sum(x * a for x, a in zip(command[:3], axis, strict=True)) >= 0.1 for command in actions
    ]


def alerts(readings, actions):
    """Return each qualifying start and measurement. It becomes known five ticks later."""
    frames, axis, radius = (readings[k] for k in ("frames", "axis", "radius"))
    if len(frames) != len(actions) + 1:
        raise ValueError("Expected a reset frame and one observation per command")
    events = {rule: {} for rule in RULES}
    if axis is None:
        if radius is not None or any(x is not None for x in frames):
            raise ValueError("Unexpected measurement without a known axis")
        return events
    if not math.isclose(math.hypot(*axis), 1, abs_tol=1e-5) or radius <= 0:
        raise ValueError("Invalid measured opening")
    advances = forward(actions, axis)
    for end in range(WINDOW, len(frames)):
        start = end - WINDOW
        tool, rigid, wrist = frames[start]
        if rigid is None or sum(advances[start:end]) < 3:
            continue
        excursion = max(f[0] for f in frames[start : end + 1]) - tool
        if excursion <= 5 and near(rigid, radius):
            events["rigid"][start] = ("rigid", excursion)
        estimate, label = (wrist, "wrist") if wrist is not None else (rigid, "fallback")
        if near(estimate, radius):
            events["without_progress"][start] = (label, excursion)
            if excursion <= 5:
                events["camera"][start] = (label, excursion)
    return events
