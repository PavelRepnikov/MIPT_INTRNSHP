"""Model vertical seating, then threading onto the observed hook."""

import numpy as np

from evaluator.vision import tools
from evaluator.vision.geometry import local, point_cloud, pose, turn
from evaluator.vision.tools import RING, TIP

from .geometry import Scene, box

SHAFT = 0.16


def frame(obs):
    fit = tools.measure(obs, "frame")
    if fit is None:
        return None
    parts = (
        box([0, 0, 0], fit["half"]),
        box([0.076, 0, 0], [0.11, 0.00375, 0.00375]),
        box([-0.03375, -0.045, 0], [0.00375, 0.046, 0.00375]),
    )
    scene = Scene("frame", fit["pose"], parts)
    if fit["target"] is None:
        scene.uncertainty = "stand_unseen"
        return scene
    rim = scene.staging = fit["target"][:3, 3]
    # Use all quarter turns of the square shaft. The solder tip goes down.
    seat = rim + [0, 0, TIP - SHAFT + 0.012]
    scene.goals = tuple(pose(seat, turn(i * np.pi / 2) @ turn(np.pi / 2, 1)) for i in range(4))
    walls = []
    for axis in (0, 1):
        for side in (-1, 1):
            xyz = rim - [0, 0, 0.075]
            xyz[axis] += side * 0.0055
            half = np.array([0.006, 0.006, 0.075])
            half[axis] = 0.0005
            walls.append(box(xyz, half))
    scene.fixture = tuple(walls)
    scene.alternatives = ((-0.018, 0.0, 0.0), (0.0, 0.0, 0.0), (0.018, 0.0, 0.0))
    return scene


def wrench(obs, arm):
    fit = tools.measure(obs, "wrench")
    if fit is None:
        return None
    scene = Scene(
        "wrench",
        fit["pose"],
        (box([0, 0, 0], fit["half"]), box([RING, 0, 0], [0.0175, 0.0175, 0.0035])),
    )
    if not fit["ring_known"]:
        scene.uncertainty = "ring_uncertain"
        return scene
    if arm is None:
        scene.uncertainty = "hook_uncertain"
        return scene
    root, end = arm
    axis = (end - root) / np.linalg.norm(end - root)
    up = np.array([0, 0, 1.0])
    rotation = np.column_stack((up, np.cross(axis, up), axis))
    center = (root + end) / 2
    scene.staging = center
    scene.goals = tuple(pose(center - up * RING, rotation @ turn(i * np.pi, 0)) for i in (0, 1))
    scene.fixture = (
        box(center, [0.00375, 0.00375, 0.0455], rotation),
        box(root - up * 0.09, [0.004, 0.004, 0.09]),
        box(end + up * 0.006, [0.004, 0.004, 0.006]),
    )
    scene.alternatives = ((-0.024, 0.0, 0.0), (0.0, 0.0, 0.0), (0.024, 0.0, 0.0))
    return scene


def supported(scene, obs, expected):
    """Check multiple visible surfaces against the predicted rigid hold.

    The round grip alone cannot constrain rotation about its axis. Look
    for both bars of the frame or the shape and plane of the larger ring.
    """
    wrench = scene.name == "wrench"
    dark, metal = [], []
    for camera in obs.cameras.values():
        rgb = camera.rgb
        black = (rgb.max(2) < 50) & (np.ptp(rgb, axis=2) < 5)
        if wrench:
            surface = (np.ptp(rgb, axis=2) < 22) & (rgb.min(2) > 55)
        else:
            surface = (rgb[:, :, 0] > 1.15 * rgb[:, :, 1]) & (rgb[:, :, 1] > 1.3 * rgb[:, :, 2])
        for mask, group in ((black, dark), (surface, metal)):
            p = point_cloud(camera, mask)
            group.append(local(p[p[:, 2] > 0.036], expected))
    x, y, z = np.vstack(dark).T
    half, radius, _ = scene.parts[0].half
    radial = np.hypot(y, z)
    near = (abs(x) < half + 0.010) & (radial < radius + 0.014)
    cylinder = (abs(x) < half + 0.003) & (abs(radial - radius) < 0.003)
    caps = (abs(abs(x) - half) < 0.003) & (radial < radius + 0.003)
    if near.sum() < 18 or (cylinder | caps)[near].mean() < 0.60:
        return False

    x, y, z = np.vstack(metal).T
    if wrench:
        radial = np.hypot(x - RING, y)
        ring = (x > RING - 0.016) & (radial < 0.030) & (abs(z) < 0.017)
        hits = (abs(radial - 0.014) < 0.006) & (abs(z) < 0.006)
        return bool(
            ring.sum() >= 12
            and hits[ring].mean() >= 0.85
            and np.ptp(z[ring]) < 0.010
            and np.ptp(y[hits]) > 0.024
        )
    shaft = (x > 0.043) & (x < 0.14) & (np.hypot(y, z) < 0.020)
    arm = (abs(x + 0.03375) < 0.020) & (y < -0.017) & (y > -0.081) & (abs(z) < 0.020)
    return bool(
        shaft.sum() >= 12
        and arm.sum() >= 12
        and ((abs(y) < 0.007) & (abs(z) < 0.007))[shaft].mean() >= 0.85
        and ((abs(x + 0.03375) < 0.007) & (abs(z) < 0.007))[arm].mean() >= 0.85
    )
