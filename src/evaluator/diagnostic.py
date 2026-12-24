"""Handwritten positive control for the two warm-ups. Keep it out of search."""

from collections.abc import Iterator
from itertools import repeat

import numpy as np

from .policy import Camera, Observation, hold

# Tool center in the wrist camera's OpenCV frame, in meters. Derived from
# the fixed hand, camera mount and TCP joint offsets in panda_v3.urdf.
TCP_IN_CAMERA = np.array([0.020, 0.0465, 0.0674])


def _cube_xy(camera: Camera, channel: int) -> np.ndarray | None:
    """Estimate a 4 cm cube's center from visible pixels on its top face."""
    rgb = camera.rgb.astype(np.float32)
    color = rgb[:, :, channel]
    other = np.delete(rgb, channel, axis=2).max(axis=2)
    y, x = np.nonzero((color > 80) & (color > 1.6 * other) & (camera.depth_m > 0))
    if not x.size:
        return None
    rays = np.linalg.solve(camera.intrinsic_cv, [x + 0.5, y + 0.5, np.ones_like(x)])
    points = rays * camera.depth_m[y, x]
    transform = camera.extrinsic_cv
    world = transform[:, :3].T @ (points - transform[:, 3:])
    top = world[:2, np.abs(world[2] - 0.04) < 0.005]
    return np.median(top, axis=1) if top.size else None


def _pick_place(source, target, height, travel_steps):
    # Each waypoint gives a tool position, gripper command and duration at 20 Hz.
    for xy, z, gripper, steps in (
        (source, 0.11, 1, 7),
        (source, 0.021, 1, 6),
        (source, 0.021, -1, 4),
        (source, 0.14, -1, 6),
        (target, 0.14, -1, travel_steps),
        (target, height, -1, 5),
        (target, height, 1, 4),
        (target, 0.16, 1, 7),
    ):
        yield from repeat((np.r_[xy, z], gripper), steps)


class RGBDCheck:
    """Exercise projection, wrist calibration, grasp, release and native scoring."""

    def __init__(self, *, pyramid: bool):
        self.pyramid = pyramid
        self.targets = None

    def _plan(self, camera: Camera) -> Iterator[tuple[np.ndarray, int]]:
        red, green = _cube_xy(camera, 0), _cube_xy(camera, 1)
        if red is None or green is None:
            return
        if not self.pyramid:
            yield from _pick_place(red, green, 0.067, 9)
            return
        blue = _cube_xy(camera, 2)
        if blue is None:
            return
        sides = green + np.array([[0.052, 0], [-0.052, 0]])
        bottom = max(sides, key=lambda point: np.linalg.norm(point - blue))
        yield from _pick_place(red, bottom, 0.026, 15)
        yield from _pick_place(blue, (bottom + green) / 2, 0.067, 15)

    def __call__(self, obs: Observation) -> np.ndarray:
        if self.targets is None:
            self.targets = self._plan(obs.cameras["base_camera"])
        target = next(self.targets, None)
        action = hold(obs)
        if target is not None:
            position, gripper = target
            wrist = obs.cameras["hand_camera"].extrinsic_cv
            tcp = wrist[:, :3].T @ (TCP_IN_CAMERA - wrist[:, 3])
            action[:3] = np.clip(14 * (position - tcp), -0.75, 0.75)
            action[-1] = gripper
        return action
