"""The sensor and action interface shared by the warm-up tasks."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Camera:
    rgb: np.ndarray  # H x W x 3, uint8
    depth_m: np.ndarray  # H x W, optical-axis depth, 0 for missing pixels
    intrinsic_cv: np.ndarray  # 3 x 3
    extrinsic_cv: np.ndarray  # 3 x 4, calibrated world-to-camera transform


@dataclass(frozen=True)
class Observation:
    qpos: np.ndarray  # seven Panda joints and two finger positions
    qvel: np.ndarray
    cameras: dict[str, Camera]  # empty during a physics-only check


Policy = Callable[[Observation], np.ndarray]


def validate_action(action) -> np.ndarray:
    values = np.asarray(action)
    if values.shape != (7,) or values.dtype.kind not in "iuf":
        raise ValueError("Expected seven numeric controller values")
    if not np.isfinite(values).all() or (values < -1).any() or (values > 1).any():
        raise ValueError("Controller values must be finite and in [-1, 1]")
    return values.astype(np.float32, copy=True)


def hold(obs: Observation) -> np.ndarray:
    """Hold the arm still and keep the gripper open."""
    return np.array([0, 0, 0, 0, 0, 0, 1], dtype=np.float32)


class Smoke:
    """Move sideways and back, closing and reopening the fingers to test the interface."""

    def __init__(self):
        self.step = 0

    def __call__(self, obs: Observation) -> np.ndarray:
        action = hold(obs)
        if self.step < 16:
            action[1] = 0.1 if self.step < 8 else -0.1
            if self.step < 8 and obs.qpos[-2:].sum() > 0.015:
                action[-1] = -1
        self.step += 1
        return action
