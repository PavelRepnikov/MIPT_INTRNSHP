"""Match a loose polyomino to depth discontinuities in the board's top face.

Only the public grid dimensions and the observed surfaces are used. No catalog
indices, layout generator, simulator identities or ground-truth poses.
"""

import numpy as np

from .geometry import local, point_cloud, pose, turn

CELL = 0.016
TILE = 0.13
TOP = 0.020
GAP = 0.0015


def cell_centers(mask):
    return (np.argwhere(mask) - (np.array(mask.shape) - 1) / 2) * CELL


def _holes(obs):
    corners = []
    rays = []
    pieces = []
    for camera in obs.cameras.values():
        cloud = point_cloud(camera)
        colors = camera.rgb[camera.depth_m > 0]
        x, y, z = cloud.T
        board = (abs(x) < 0.135) & (abs(y) < 0.201)
        corners.append(cloud[board & (abs(z - TOP) < 0.0014), :2])
        pieces.append(
            cloud[board & (abs(z - 2 * TOP) < 0.0015) & (np.ptp(colors, axis=1) > 60), :2]
        )
        ext = camera.extrinsic_cv
        eye = -ext[:, :3].T @ ext[:, 3]
        below = cloud[board & (z < TOP - 0.004) & (z > -0.002)]
        # Project onto the board plane to undo parallax through the opening.
        rays.append(
            eye[:2] + (below[:, :2] - eye[:2]) * ((eye[2] - TOP) / (eye[2] - below[:, 2:3]))
        )
    plane = np.vstack(corners)
    points = np.vstack(pieces)
    if len(plane) < 100 or np.max(abs(np.ptp(plane, axis=0) - [2 * TILE, 3 * TILE])) > 0.008:
        return points, []
    center = (plane.min(0) + plane.max(0)) / 2
    openings = []
    holes = np.vstack(rays)
    for i in (-0.5, 0.5):
        for j in (-1, 0, 1):
            xy = center + TILE * np.array([i, j])
            near = holes - xy
            near = near[np.all(abs(near) < 0.045, axis=1)]
            if len(near) < 24:
                continue
            dims = np.rint(2 * np.max(abs(near), axis=0) / CELL).astype(int)
            if np.any(dims < 1) or np.any(dims > 5):
                continue
            cell = np.floor(near / CELL + dims / 2).astype(int)
            valid = np.all((cell >= 0) & (cell < dims), axis=1)
            hits = np.zeros(dims, int)
            np.add.at(hits, tuple(cell[valid].T), 1)
            mask = hits >= max(4, hits.max() * 0.22)
            if mask.sum() in (4, 5) and mask.any(axis=0).all() and mask.any(axis=1).all():
                openings.append((xy, mask))
    return points, openings


def _match(points, openings, *, held=False):
    """Fit the visible top at every yaw and reject competing matches."""
    angles = np.deg2rad(np.arange(-20, 21) if held else np.arange(360))
    cs, sn = np.cos(angles), np.sin(angles)
    rotations = np.stack((cs, -sn, sn, cs), axis=1).reshape(-1, 2, 2)
    projected = points @ rotations
    mid = (projected.max(1) + projected.min(1)) / 2
    sizes = np.ptp(projected, axis=1)
    centered = projected - mid[:, None, :]
    options = []
    for target, mask in openings:
        dims = np.array(mask.shape) * CELL - 2 * GAP
        indices = np.flatnonzero(np.max(abs(sizes - dims), axis=1) < 0.006)
        if not len(indices):
            continue
        coords = centered[indices]
        cells = cell_centers(mask)
        distance = np.max(abs(coords[:, :, None] - cells), axis=-1)
        # Reward coverage in both directions. A cropped arm cannot identify
        # a shape if another opening could explain the same partial view.
        outside = np.maximum(0, distance.min(2) - CELL / 2)
        coverage = distance.min(1).max(1)
        cost = (outside**2).mean(1) ** 0.5 + np.linalg.norm(sizes[indices] - dims, axis=1) * 0.14
        cost += np.maximum(0, coverage - 0.004)
        n = indices[cost.argmin()]
        period = next(k for k in (1, 2, 4) if np.array_equal(mask, np.rot90(mask, k)))
        delta = (indices - n + 45 * period) % (90 * period) - 45 * period
        uncertain = np.any((abs(delta) > 10) & (cost <= cost.min() + 0.00045))
        # A missing cell or a poorly resolved corner can leave yaw ambiguous
        # even when the bounding rectangle looks right.
        uncertain |= np.linalg.norm(centered[n, :, None] - cells, axis=-1).min(0).max() > 0.003
        location = rotations[n] @ mid[n]
        options.append((cost.min(), location, angles[n], target, mask, period, uncertain))
    options.sort(key=lambda m: m[0])
    if not options or options[0][0] > 0.0013 or options[0][-1]:
        return None
    if len(options) > 1 and options[1][0] < options[0][0] + 0.0007:
        return None
    return options[0][:-1]


def track(obs, expected, grid):
    """Refit a lifted silhouette, allowing the piece to slip within the hand."""
    if grid is None:
        return None
    bounds = np.array(grid.shape) * CELL / 2 + 0.017
    clouds = []
    for camera in obs.cameras.values():
        points = local(point_cloud(camera, np.ptp(camera.rgb, axis=2) > 60), expected)
        near = (abs(points[:, :2]) < bounds).all(1) & (abs(points[:, 2] - TOP / 2) < 0.009)
        clouds.append(points[near])
    points = np.vstack(clouds)
    if len(points) < 20:
        return None
    h = np.percentile(points[:, 2], 85)
    top = points[abs(points[:, 2] - h) < 0.0017]
    if len(top) < 20:
        return None
    # A tilted or clipped surface cannot certify a stable grip. Require
    # enough depth support for the top plane and the measured outline.
    a, b, _ = np.linalg.lstsq(
        np.column_stack((top[:, :2], np.ones(len(top)))), top[:, 2], rcond=None
    )[0]
    if np.hypot(a, b) > np.tan(np.deg2rad(4)):
        return None
    fit = _match(top[:, :2], [(np.zeros(2), grid)], held=True)
    if fit is None:
        return None
    _, center, yaw, *_ = fit
    return expected @ pose([*center, np.median(top[:, 2]) - TOP / 2], turn(yaw))


def measure(obs):
    points, openings = _holes(obs)
    if len(points) < 20:
        return None
    match = _match(points, openings)
    if match is None:
        mid = (points.max(0) + points.min(0)) / 2
        return {
            "pose": pose([*mid, 1.5 * TOP]),
            "half": np.r_[np.ptp(points, axis=0) / 2, TOP / 2],
            "target": None,
            "grid": None,
            "period": None,
        }
    _, center, angle, xy, mask, period = match
    return {
        "pose": pose([*center, 1.5 * TOP], turn(angle)),
        "half": np.r_[np.array(mask.shape) * CELL / 2 - GAP, TOP / 2],
        "target": pose([*xy, TOP]),
        "grid": mask,
        "period": period,
    }
