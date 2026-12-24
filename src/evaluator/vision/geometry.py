"""Project calibrated depth into the table frame. Poses map local to table."""

import math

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


def yaw(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def fit_top(top, size, support_z):
    """Fit the known x and y extents to an N x 2 horizontal surface."""
    if len(top) < 8:
        return None
    # Bound the cost even for a full-frame close-up. Search over distinct
    # orientations and fit extents using the known footprint.
    top = top[:: math.ceil(len(top) / 2048)]
    angles = np.deg2rad(np.arange(90 if size[0] == size[1] else 180))
    directions = np.stack((np.cos(angles), np.sin(angles)))
    x = top @ directions
    y = top @ np.stack((-directions[1], directions[0]))
    spans = np.stack((np.ptp(x, axis=0), np.ptp(y, axis=0)))
    residuals = spans / size[:2, None] - 1
    best = np.argmin((residuals**2).sum(axis=0))
    if np.max(np.abs(residuals[:, best])) > 0.25:
        return None
    # A thin diagonal sliver can have plausible extents along both axes.
    # A full, uniformly sampled face has normalized standard deviation 0.289.
    normalized = np.stack((x[:, best], y[:, best])) / size[:2, None]
    normalized -= normalized.mean(axis=1, keepdims=True)
    if np.linalg.eigvalsh(normalized @ normalized.T / len(top))[0] < 0.15**2:
        return None
    center = [(axis[:, best].min() + axis[:, best].max()) / 2 for axis in (x, y)]
    pose = np.eye(4)
    pose[:3, :3] = yaw(angles[best])
    pose[:2, 3] = pose[:2, :2] @ center
    pose[2, 3] = support_z + size[2] / 2
    return pose
