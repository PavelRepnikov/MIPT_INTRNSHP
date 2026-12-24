"""Assemble a bounded public-camera estimator around one immutable motor program."""

import inspect
from dataclasses import astuple, dataclass

import numpy as np

from evaluator import protocol, robot

from ..policy import require

WINDOWS = ((1,), (1, 14, 28, 46), (1, 7, 17, 28, 36, 46), (1, 36, 46))
RULES = ("retry", "center", "edges", "bounds", "votes")
FIELDS = {
    "rule": (0, 4),
    "window": (0, len(WINDOWS) - 1),
    "merge": (0, 1),
    "depth10": (15, 85),
    "size10": (-8, 8),
    "side10": (-14, 14),
    "up10": (-14, 14),
}


@dataclass(frozen=True)
class Fit:
    rule: int
    window: int = 2
    merge: int = 1
    depth10: int = 50
    size10: int = 0
    side10: int = 0
    up10: int = 0

    def __post_init__(self):
        for key, (lo, hi) in FIELDS.items():
            n = getattr(self, key)
            require(type(n) is int and lo <= n <= hi, key)
        if self.rule == 0:
            require(astuple(self)[1:] == (2, 1, 50, 0, 0, 0), "fixed retry")
        if self.rule == 1:
            require(self.size10 == 0, "box center has no size correction")
        require(self.window or self.merge, "single view has no aggregation choice")


def eligible(obs):
    """The original program's only opening checks at the first reset."""
    lm = robot.landmarks(obs, "peg")
    return (
        lm is not None
        and lm["face"] is not None
        and lm["target"] is None
        and robot.peg_opening(obs, lm["face"], lm["half"], square=True) is None
    )


def rays(camera, face, half, depth10, point_cloud):
    """Two public ray sets in millimeters. The fitted front plane stays fixed."""
    rot, center = face[:3, :3], face[:3, 3]
    ext = camera.extrinsic_cv
    eye = (-ext[:, :3].T @ ext[:, 3] - center) @ rot
    xyz = (point_cloud(camera) - center) @ rot
    xyz = xyz[(xyz[:, 0] > -0.003) & (abs(xyz[:, 1]) < 0.25) & (xyz[:, 2] < 0.29)]
    if not len(xyz) or eye[0] >= -0.004:
        return np.empty((0, 2)), np.empty((0, 2))
    hits = eye[1:] + (xyz[:, 1:] - eye[1:]) * (eye[0] / (eye[0] - xyz[:, :1]))
    length = half[0]
    region = (abs(hits[:, 0]) < 0.82 * length) & (abs(hits[:, 1] - length) < 0.82 * length)
    inside = hits[region & (xyz[:, 0] > depth10 / 10000)]
    solid = hits[abs(xyz[:, 0]) < 0.0015]
    return inside * 1000, solid * 1000


def edges(inside, solid, radius, use_bounds):
    """Estimate each edge from the transition between through-rays and the visible face."""
    lo, hi = inside.min(0), inside.max(0)
    near, far = hi - radius, lo + radius
    mid = (lo + hi) / 2
    for k in (0, 1):
        j = 1 - k
        inset = min(2, (hi[j] - lo[j]) / 5)
        crossing = (solid[:, j] > lo[j] + inset) & (solid[:, j] < hi[j] - inset)
        u = solid[crossing, k]
        left = u[(lo[k] - 8 < u) & (u < lo[k])]
        right = u[(hi[k] < u) & (u < hi[k] + 8)]
        guesses = []
        if len(left):
            near[k] = max(near[k], left.max() + radius)
            guesses.append((left.max() + lo[k]) / 2 + radius)
        if len(right):
            far[k] = min(far[k], right.min() - radius)
            guesses.append((right.min() + hi[k]) / 2 - radius)
        if guesses and not use_bounds:
            mid[k] = np.mean(guesses)
    return (near + far) / 2 if use_bounds else mid


def vote(inside, solid, radius):
    """Score nearby square centers by ray agreement, with a soft boundary of one millimeter."""
    lo, hi = inside.min(0), inside.max(0)
    mid = (lo + hi) / 2
    reach = np.maximum(2, radius - (hi - lo) / 2 + 2)
    a, b = [np.arange(-d, d + 0.25, 0.5) + m for d, m in zip(reach, mid, strict=True)]
    face = solid[(abs(solid - mid) <= radius + reach + 1).all(axis=1)]

    def support(xy):
        x = np.clip(radius + 0.5 - abs(a[:, None] - xy[:, 0]), 0, 1)
        z = np.clip(radius + 0.5 - abs(b[:, None] - xy[:, 1]), 0, 1)
        return x @ z.T

    score = support(inside) - support(face)
    # A finite pixel spacing can leave a plateau. Its center avoids a systematic
    # shift toward the visible part of a partly occluded hole.
    p, q = np.nonzero(score >= score.max() - 1e-8)
    centers = np.column_stack((a[p], b[q]))
    return centers[np.square(centers - centers.mean(0)).sum(1).argmin()]


def infer(frames, face, half, settings):
    rule, _, merge, _, size10, side10, up10 = settings
    if not frames or rule == 0:
        return None
    if merge and len(frames) > 1:
        inside, solid = [
            np.unique(np.concatenate(parts).round(2), axis=0) for parts in zip(*frames, strict=True)
        ]
    else:
        inside, solid = max(frames, key=lambda x: len(x[0]))
    radius = 1000 * half[1] + 3 + size10 / 10
    if len(inside) < 6 or not 12 <= radius <= 32:
        return None
    span = np.ptp(inside, axis=0)
    if span.min() < 1 or span.max() > 2 * radius + 6:
        return None
    if rule == 1:
        mid = (inside.min(0) + inside.max(0)) / 2
    elif rule == 4:
        mid = vote(inside, solid, radius)
    else:
        mid = edges(inside, solid, radius, rule == 3)
    mid += np.array([side10, up10]) / 10
    length = half[0] * 1000
    if not np.isfinite(mid).all() or abs(mid[0]) > length or abs(mid[1] - length) > length:
        return None
    result = face.copy()
    result[:3, 3] += face[:3, 1:3] @ (mid / 1000)
    return result


def with_measurement(original, memory, settings, steps, helpers):
    """Use pickup frames only. Until transport, the existing program never moves to the hole."""
    frames = []
    step = 0
    active = False

    def act(obs):
        nonlocal step, active
        step += 1
        command = original(obs)
        if step == 1:
            active = (
                memory.get("face") is not None
                and memory.get("peg_half") is not None
                and memory.get("target") is None
            )
        if not active or step not in steps:
            return command
        face, half = memory["face"], memory["peg_half"]
        target = None
        if step > 1:
            target = helpers.peg_opening(obs, face, half)
            if target is None:
                target = helpers.peg_opening(obs, face, half, square=True)
        if target is None and settings[0]:
            frames.append(
                rays(obs.cameras["base_camera"], face, half, settings[3], helpers.point_cloud)
            )
            if step == steps[-1]:
                target = infer(frames, face, half, settings)
        if target is not None:
            memory["target"] = target
            active = False
        return command

    return act


def compile_policy(base, fit):
    """All candidates contain the exact same original Python source as their prefix."""
    require(isinstance(fit, Fit) and b"_memory = {}" in base, "program and estimator")
    functions = [rays, edges, vote, infer, with_measurement]
    suffix = "\n\n".join(inspect.getsource(f) for f in functions)
    line = f"act = with_measurement(act, _memory, {astuple(fit)!r}, {WINDOWS[fit.window]!r}, robot)"
    program = base + f"\n\n{suffix}\n\n{line}\n".encode()
    require(len(program) <= protocol.MAX_SOURCE, "sandbox size")
    return program
