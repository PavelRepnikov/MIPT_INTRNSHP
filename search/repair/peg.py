"""Build the measured socket and the halfway insertion target."""

import numpy as np

from evaluator.vision import peg
from evaluator.vision.geometry import local, point_cloud, pose, turn

from .geometry import Scene, box

REAR_FRACTIONS = (0.40, 0.60, 0.75)


def tip_visible(obs, scene):
    """Partial arrival evidence only. This cannot certify a rigid grasp."""
    if not scene.goals:
        return False
    for camera in obs.cameras.values():
        orange, _ = peg.colors(camera)
        p = local(point_cloud(camera, orange), scene.goals[0])
        near = p[(abs(p[:, 0]) < 0.030) & (np.linalg.norm(p[:, 1:], axis=1) < 0.050)]
        if len(near) >= 20 and np.ptp(near, axis=0).max() >= 0.020:
            return True
    return False


def estimate(obs):
    fit = peg.measure(obs)
    if fit is None:
        return None
    length, radius, _ = fit["half"]
    scene = Scene("peg", fit["pose"], (box([0, 0, 0], fit["half"]),))
    if fit["face"] is None:
        scene.uncertainty = "fixture_unseen"
        return scene
    center = fit["face"][:3, 3]
    rotation = fit["face"][:3, :3]
    scene.staging = center + np.array([0, 0, length])
    if fit["target"] is None:
        scene.uncertainty = "opening_uncertain"
        return scene
    goal = fit["target"][:3, 3]
    opening = rotation[:, 1:].T @ (goal - center)
    # The center of a halfway inserted peg lies on the face plane. All four
    # rolls about its long axis are equivalent for the square cross-section.
    scene.goals = tuple(pose(goal, rotation @ turn(i * np.pi / 2, 0)) for i in range(4))
    scene.staging = goal
    # The known block depth is one full peg length. Each pair of walls spans
    # the full perpendicular dimension, with the offset measured above.
    side = radius + 0.003
    walls = []
    for i, edges in ((1, (-length, length)), (2, (0, 2 * length))):
        for boundary, sign in zip(edges, (-1, 1), strict=True):
            lip = opening[i - 1] + sign * side
            position = np.array([length, 0.0, length])
            half = np.full(3, length)
            position[i] = (boundary + lip) / 2
            half[i] = abs(boundary - lip) / 2
            walls.append(box(center + rotation @ position, half, rotation))
    scene.fixture = tuple(walls)
    scene.alternatives = tuple((-f * length, 0.0, 0.0) for f in REAR_FRACTIONS)
    return scene
