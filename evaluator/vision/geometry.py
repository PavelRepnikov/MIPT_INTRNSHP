"""Project calibrated depth into the table frame. Poses map local to table."""

import numpy as np


def point_cloud(camera, mask=None):
    """Unproject positive optical depth at pixel centers to an N x 3 array."""
    valid = camera.depth_m > 0
    if mask is not None:
        mask = np.asarray(mask)
        if mask.shape != valid.shape or mask.dtype != np.bool_:
            raise ValueError("Expected a boolean image mask")
        valid &= mask
    y, x = np.nonzero(valid)
    if not x.size:
        return np.empty((0, 3))
    rays = np.linalg.solve(camera.intrinsic_cv, [x + 0.5, y + 0.5, np.ones_like(x)])
    points = rays * camera.depth_m[y, x]
    transform = camera.extrinsic_cv
    return (transform[:, :3].T @ (points - transform[:, 3:])).T


def pose(position, rotation=None):
    value = np.eye(4)
    value[:3, 3] = position
    if rotation is not None:
        value[:3, :3] = rotation
    return value


def turn(theta, axis=2):
    a, b = (axis + 1) % 3, (axis + 2) % 3
    c, s = np.cos(theta), np.sin(theta)
    out = np.eye(3)
    out[a, a] = out[b, b] = c
    out[a, b], out[b, a] = -s, s
    return out


def local(points, transform):
    return (points - transform[:3, 3]) @ transform[:3, :3]
