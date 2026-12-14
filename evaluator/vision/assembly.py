"""Fit upright red wooden parts at rest using their known top dimensions."""

import numpy as np

from .geometry import fit_top, local, point_cloud, turn


def wood(camera):
    r, g, b = camera.rgb.astype(np.int16).transpose(2, 0, 1)
    mask = (r > 20) & (r > 1.4 * g) & (r > 1.4 * b) & (camera.depth_m > 0)
    points = point_cloud(camera, mask)
    # A vertical side crosses all lower height bands. Keep pixels with
    # locally coplanar support in both image directions for the top fits.
    z = np.full(mask.shape, np.nan)
    z[mask] = points[:, 2]
    border = np.pad(z, 1, constant_values=np.nan)
    row = np.fmin(abs(z - border[1:-1, :-2]), abs(z - border[1:-1, 2:]))
    col = np.fmin(abs(z - border[:-2, 1:-1]), abs(z - border[2:, 1:-1]))
    top = (row < 0.0004) & (col < 0.0004)
    return points, points[top[mask]]


def _surface(points, height, size):
    # Near the nominal height, reject side walls by keeping the densest
    # horizontal layer. The base is a ring and the cap roof has a raised knob.
    candidates = points[abs(points[:, 2] - height) < 0.003]
    if len(candidates) < 8:
        return None
    levels, counts = np.unique(np.round(candidates[:, 2], 3), return_counts=True)
    top = candidates[abs(candidates[:, 2] - levels[counts.argmax()]) < 0.0006]
    if len(top) < 8:
        return None
    return fit_top(top[:, :2], np.array(size), np.median(top[:, 2]) - height)


def _slot(points, cap):
    # Only one of the two axes of the square roof can have material
    # under its center strip. Ambiguous side views give no direction.
    x, y, z = local(points, cap).T
    lower = (abs(x) < 0.064) & (abs(y) < 0.064) & (z > -0.073) & (z < -0.007)
    a, b = (np.count_nonzero(lower & (abs(v) < 0.014)) for v in (x, y))
    if max(a, b) < 5 or min(a, b) > max(a, b) / 4:
        return False
    if a > b:
        cap[:3, :3] = cap[:3, :3] @ turn(np.pi / 2)
    return True


def measure(obs, name):
    """Return a measured piece center and the base opening frame, or abstain."""
    if not obs.cameras:
        return None
    views = [wood(camera) for camera in obs.cameras.values()]
    points = np.vstack([top for _, top in views])
    if name == "insert":
        frame = _surface(points, 0.102, (0.034, 0.102, 0.102))
        half = [0.051] * 3
        known = True
    else:
        frame = _surface(points, 0.120, (0.120, 0.120, 0.160))
        half = [0.060, 0.060, 0.080]
        known = frame is not None and _slot(
            np.vstack([all_points for all_points, _ in views]), frame
        )
    if frame is None:
        return None
    ring = _surface(points, 0.038, (0.190, 0.190, 0.038))
    return {"pose": frame, "target": ring, "half": np.array(half), "axis_known": known}
