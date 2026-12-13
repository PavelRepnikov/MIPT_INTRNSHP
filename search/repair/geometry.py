"""Table-frame rigid transforms and simple shapes. Lengths are in meters."""

from dataclasses import dataclass

import numpy as np

from evaluator.vision.geometry import pose


@dataclass
class Box:
    transform: np.ndarray
    half: np.ndarray


def box(center, half, rotation=None):
    return Box(pose(center, rotation), np.array(half, dtype=float))


@dataclass
class Scene:
    """One estimated object, its pre-grasp geometry and plausible last held poses.

    Fixture boxes and goals are in the table frame. The object's solid parts
    and possible pinch locations use its own frame.
    """

    name: str
    pickup: np.ndarray
    parts: tuple[Box, ...]
    goals: tuple[np.ndarray, ...] = ()
    fixture: tuple[Box, ...] = ()
    alternatives: tuple[tuple[float, float, float], ...] = ()
    # Estimate can supply a coarse staging point even when the target is ambiguous.
    staging: np.ndarray | None = None
    uncertainty: str | None = None
    grid: np.ndarray | None = None
