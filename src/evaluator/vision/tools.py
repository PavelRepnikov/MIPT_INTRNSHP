"""Visible landmarks for the two operations in ToolHang.

The geometry constants below are part dimensions. All positions are estimated
from depth. Only a visibly stable hook can serve as the wrench target.
"""

import numpy as np

from .geometry import point_cloud, pose, turn

TIP = 0.18695
RING = 0.09353


def _grip(camera, name):
    rgb = camera.rgb
    dark = (rgb.max(2) < 50) & (np.ptp(rgb, axis=2) < 5)
    pts = point_cloud(camera, dark)
    x, y, z = pts.T
    frame = name == "frame"
    # Separate the two handles on the pre-grasp table, then reject stray
    # pixels on the metal ends and fingers using the measured handle extent.
    pts = pts[
        (abs(x) < 0.18) & (y < -0.060) & (z > 0.003) & (z < 0.075) & ((x < 0) if frame else (x > 0))
    ]
    if len(pts) < 40:
        return None
    length, radius = (0.0635, 0.0127) if frame else (0.080, 0.015)
    pts = pts[np.linalg.norm(pts - np.median(pts, axis=0), axis=1) < length * 0.72]
    if len(pts) < 40:
        return None
    axis = np.linalg.eigh(np.cov(pts[:, :2].T))[1][:, 1]
    if axis[1] < 0:
        axis = -axis
    angles = np.arctan2(axis[1], axis[0]) + np.deg2rad(np.arange(-10.0, 10.1, 0.25))
    span = np.ptp(pts[:, :2] @ np.stack((-np.sin(angles), np.cos(angles))), axis=0)
    rotation = turn(angles[span.argmin()])
    data = pts @ rotation
    size = np.ptp(data, axis=0)
    if abs(size[0] - length) > 0.009 or abs(size[1] - 2 * radius) > 0.007:
        return None
    center = rotation @ ((data.min(0) + data.max(0)) / 2)
    center[2] = pts[:, 2].max() - radius
    return pose(center, rotation)


def _rings(camera, handle):
    # Estimate the span of both silver annuli along the axis perpendicular to
    # the handle. Size evidence must agree before assigning the larger end.
    rgb = camera.rgb
    points = point_cloud(camera, (np.ptp(rgb, axis=2) < 22) & (rgb.min(axis=2) > 55))
    along, across, height = ((points - handle[:3, 3]) @ handle[:3, :3]).T
    diameters = []
    for sign in (1, -1):
        region = (abs(sign * along - RING) < 0.020) & (abs(height) < 0.007) & (abs(across) < 0.023)
        if region.sum() < 20:
            return False
        diameters.append(np.ptp(across[region]))
    return (
        0.031 < diameters[0] < 0.040
        and 0.025 < diameters[1] < 0.033
        and diameters[0] - diameters[1] > 0.002
    )


def socket(obs):
    """Estimate the upper rim of the offset vertical stand tube."""
    points = []
    for camera in obs.cameras.values():
        hits = point_cloud(camera)
        x, y, z = hits.T
        points.append(hits[(z > 0.150) & (z < 0.17) & (abs(x) < 0.17) & (abs(y) < 0.12)])
    hits = np.vstack(points)
    if len(hits) < 12:
        return None
    span = np.ptp(hits, axis=0)
    if not np.all((span[:2] > 0.008) & (span[:2] < 0.017)):
        return None
    return np.r_[(hits[:, :2].min(0) + hits[:, :2].max(0)) / 2, hits[:, 2].max()]


def hook(obs, rim):
    """Locate a supported horizontal arm above the previously observed stand."""
    camera = obs.cameras["base_camera"]
    points = point_cloud(camera)
    colors = camera.rgb[camera.depth_m > 0].astype(int)
    rel = points - rim
    radius = np.linalg.norm(rel[:, :2], axis=1)
    gold = (colors[:, 0] > 1.15 * colors[:, 1]) & (colors[:, 1] > 1.3 * colors[:, 2])
    # Check below and above the rim independently. A visible hook without
    # the stand under it must not authorize a wrench edit.
    stand = gold & (radius > 0.005) & (radius < 0.010) & (rel[:, 2] < -0.01) & (rel[:, 2] > -0.060)
    grip = (colors.max(1) < 50) & (np.ptp(colors, axis=1) < 5)
    handle = grip & (radius > 0.010) & (radius < 0.019) & (rel[:, 2] > 0.008) & (rel[:, 2] < 0.052)
    if stand.sum() < 12 or handle.sum() < 12:
        return None
    arm = rel[
        gold & (rel[:, 2] > 0.042) & (rel[:, 2] < 0.105) & (radius > 0.018) & (radius < 0.103)
    ]
    if len(arm) < 10:
        return None
    # The camera tends to see more of the near side. Fit a narrow strip
    # through the stand axis, instead of pointing at the visible centroid.
    xy = arm[:, :2]
    axis = np.linalg.eigh(xy.T @ xy)[1][:, 1]
    if np.median(xy @ axis) < 0:
        axis = -axis
    angles = np.arctan2(axis[1], axis[0]) + np.deg2rad(np.arange(-10, 10.01, 0.1))
    spread = np.max(abs(xy @ np.stack((-np.sin(angles), np.cos(angles)))), axis=0)
    angle = angles[spread.argmin()]
    direction = np.array([np.cos(angle), np.sin(angle)])
    along = arm[:, :2] @ direction
    if np.ptp(along) < 0.043 or along.max() < 0.077 or spread.min() > 0.006:
        return None
    z = arm[along < 0.080, 2]  # exclude the upturned end
    if len(z) < 8 or not 0.004 < np.ptp(z) < 0.013:
        return None
    height = (z.min() + z.max()) / 2
    if abs(height - 0.072) > 0.010:
        return None
    start = rim + [0, 0, height]
    return np.stack((start, start + np.r_[direction * 0.091, 0.0]))


def measure(obs, name):
    camera = obs.cameras["base_camera"]
    start = _grip(camera, name)
    if start is None:
        return None
    if name == "frame":
        rim = socket(obs)
        return {
            "pose": start,
            "half": np.array([0.03175, 0.0127, 0.0127]),
            "target": None if rim is None else pose(rim),
        }
    return {
        "pose": start,
        "half": np.array([0.04, 0.015, 0.015]),
        "target": None,
        "ring_known": bool(_rings(camera, start)),
    }
