"""Sensor-only geometry and action primitives for the tabletop Panda.

Positions use the calibrated table frame in meters. Poses map local column
vectors into that frame. All calculations run inside the worker.
"""

import math
from dataclasses import dataclass

import numpy as np

OPEN, CLOSE = 1.0, -1.0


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


def _vector(value, size):
    data = np.asarray(value, dtype=float)
    if data.shape != (size,) or not np.isfinite(data).all():
        raise ValueError(f"Expected {size} finite numbers")
    return data


def _yaw(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def box_pose(camera, mask, size, support_z=0.0):
    """Fit the visible top of one upright box with known side lengths.

    Returns a 4 x 4 center pose or None for insufficient support. Yaw is
    ambiguous modulo 180 degrees for rectangles and 90 degrees for squares.
    """
    size = _vector(size, 3)
    if (size <= 0).any() or not np.isfinite(support_z):
        raise ValueError("Expected positive side lengths and a finite support height")
    points = point_cloud(camera, mask)
    top = points[np.abs(points[:, 2] - support_z - size[2]) < 0.003, :2]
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
    pose[:3, :3] = _yaw(angles[best])
    pose[:2, 3] = pose[:2, :2] @ center
    pose[2, 3] = support_z + size[2] / 2
    return pose


# Fixed joint origins, X rotations in quarter turns, and limits from the
# pinned panda_v3.urdf. The two simulators differ at the base and wrist.
_ORIGINS = np.array(
    [
        [0, 0, 0.333],
        [0, 0, 0],
        [0, -0.316, 0],
        [0.0825, 0, 0],
        [-0.0825, 0.384, 0],
        [0, 0, 0],
        [0.088, 0, 0],
    ]
)
_TURNS = (0, -1, 1, 1, -1, 1, 1)
_LOW = np.array([-2.8973, -1.7628, -2.8973, -3.0718, -2.8973, -0.0175, -2.8973])
_HIGH = np.array([2.8973, 1.7628, 2.8973, -0.0698, 2.8973, 3.7525, 2.8973])


def _arm(qpos):
    joints = np.asarray(qpos)
    if joints.shape not in ((7,), (9,)):
        raise ValueError("Expected seven arm joints or nine joint positions")
    return _vector(joints[:7], 7)


def _orientation(target, current):
    target = np.asarray(target, dtype=float)
    if (
        target.shape != (3, 3)
        or not np.allclose(target.T @ target, np.eye(3), atol=1e-5)
        or np.linalg.det(target) < 0
    ):
        raise ValueError("Expected a proper 3 x 3 rotation matrix")
    delta = target @ current.T
    angle = math.acos(np.clip((np.trace(delta) - 1) / 2, -1, 1))
    if angle < 1e-8:
        return np.zeros(3)
    if math.pi - angle < 1e-5:
        # Near 180 degrees the antisymmetric part vanishes.
        return np.linalg.eigh(delta + delta.T)[1][:, -1] * angle
    skew = delta - delta.T
    return skew[[2, 0, 1], [1, 2, 0]] * (angle / (2 * math.sin(angle)))


def gripper(command):
    """Open or close the fingers while holding the current arm pose."""
    if not -1 <= command <= 1:
        raise ValueError("Expected a gripper command in [-1, 1]")
    return np.array([0, 0, 0, 0, 0, 0, command], dtype=np.float32)


@dataclass(frozen=True)
class Panda:
    """Fixed mount, tool transform and controller calibration. No environment data."""

    base: tuple[float, float, float]
    tool_yaw: float
    tool_z: float
    position_gain: float
    rotation_scale: float

    OPEN, CLOSE = OPEN, CLOSE
    point_cloud = staticmethod(point_cloud)
    box_pose = staticmethod(box_pose)
    gripper = staticmethod(gripper)

    def _chain(self, qpos):
        q = _arm(qpos)
        rotation, position = np.eye(3), np.array(self.base)
        origins, axes = np.empty((7, 3)), np.empty((7, 3))
        for i, angle in enumerate(q):
            position += rotation @ _ORIGINS[i]
            turn = _TURNS[i]
            if turn:
                rotation = rotation @ np.array([[1, 0, 0], [0, 0, -turn], [0, turn, 0]])
            origins[i], axes[i] = position, rotation[:, 2]
            rotation = rotation @ _yaw(angle)
        pose = np.eye(4)
        pose[:3, :3] = rotation @ _yaw(self.tool_yaw)
        pose[:3, 3] = position + rotation[:, 2] * self.tool_z
        return pose, origins, axes

    def fk(self, qpos):
        """Table-from-tool 4 x 4 pose from seven arm joints or all nine positions."""
        return self._chain(qpos)[0]

    def ik(self, qpos, position, rotation=None):
        """Local joint-limited damped least squares. No collision or path guarantee."""
        target = _vector(position, 3)
        q = np.clip(_arm(qpos), _LOW, _HIGH)
        if rotation is None:
            rotation = self.fk(q)[:3, :3]
        for _ in range(80):
            pose, origins, axes = self._chain(q)
            dp = target - pose[:3, 3]
            dr = _orientation(rotation, pose[:3, :3])
            if np.linalg.norm(dp) < 0.001 and np.linalg.norm(dr) < 0.01:
                return q
            jacobian = np.vstack((np.cross(axes, pose[:3, 3] - origins).T, axes.T))
            update = jacobian.T @ np.linalg.solve(
                jacobian @ jacobian.T + 0.001 * np.eye(6), np.concatenate((dp, dr))
            )
            q = np.clip(q + update / max(1, np.max(np.abs(update)) / 0.2), _LOW, _HIGH)
        return None

    def move(self, qpos, position, rotation=None, *, grip=OPEN):
        """One bounded Cartesian command. Call again on each new observation."""
        current = self.fk(qpos)
        action = gripper(grip)
        action[:3] = np.clip(
            self.position_gain * (_vector(position, 3) - current[:3, 3]), -0.75, 0.75
        )
        if rotation is not None:
            error = _orientation(rotation, current[:3, :3])
            # ManiSkill uses signed XYZ deltas. OSC_POSE uses a rotation vector.
            delta = error / self.rotation_scale
            action[3:6] = delta / max(1.0, np.linalg.norm(delta) / 0.75)
        return action


MANISKILL = Panda((-0.615, 0.0, 0.0), -math.pi / 4, 0.107 + 0.1034, 14, -0.1)
# Panda XML uses a rounded wrist quaternion, then a -90 degree gripper mount.
# The arm base is raised 112 mm above the table by the default pedestal.
TOOLHANG = Panda(
    (-0.56, 0.0, 0.112), -2 * math.atan2(0.383, 0.924) - math.pi / 2, 0.1065 + 0.097, 20, 0.5
)

# Preserve the original module API for the warm-ups and trusted ManiSkill callbacks.
fk, ik, move = MANISKILL.fk, MANISKILL.ik, MANISKILL.move
