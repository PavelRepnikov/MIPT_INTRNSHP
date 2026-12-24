"""Build a board from the observed recess and enumerate equivalent release poses."""

import numpy as np

from evaluator.vision import kits
from evaluator.vision.geometry import pose, turn
from evaluator.vision.kits import CELL, GAP, TILE, TOP

from .geometry import Scene, box


def _walls(mask, xy):
    half = TILE / 2
    walls = []
    # Tile the solid complement of the measured cells, including the border.
    edges = [np.r_[-half, (np.arange(n + 1) - n / 2) * CELL, half] for n in mask.shape]
    for i, row in enumerate(np.pad(mask, 1)):
        lo, hi = edges[0][i : i + 2]
        bounds = np.flatnonzero(np.diff(np.r_[False, ~row, False]))
        for left, right in bounds.reshape(-1, 2):
            a, b = edges[1][[left, right]]
            walls.append(
                box(
                    [xy[0] + (lo + hi) / 2, xy[1] + (a + b) / 2, TOP / 2],
                    [(hi - lo) / 2, (b - a) / 2, TOP / 2],
                )
            )
    return tuple(walls)


def estimate(obs):
    fit = kits.measure(obs)
    if fit is None:
        return None
    pickup = fit["pose"]
    if fit["target"] is None:
        return Scene(
            "piece", pickup, (box([0, 0, 0], fit["half"]),), uncertainty="ambiguous_recess"
        )
    mask, period = fit["grid"], fit["period"]
    xy = fit["target"][:2, 3]
    cells = kits.cell_centers(mask)
    parts = tuple(box([*p, 0], [CELL / 2 - GAP, CELL / 2 - GAP, TOP / 2]) for p in cells)
    # Aim to release at the lip, before gravity seats the piece. Testing
    # finger clearance at the fully seated pose would imply a deeper grasp.
    staging = np.r_[xy, 1.5 * TOP]
    goals = tuple(pose(staging, turn(k * np.pi / 2)) for k in range(0, 4, period))
    choices = tuple((*p, 0.006) for p in cells)
    return Scene("piece", pickup, parts, goals, _walls(mask, xy), choices, staging, grid=mask)
