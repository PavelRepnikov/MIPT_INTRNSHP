"""Synthetic camera and kinematics checks, independent of simulator state."""

import numpy as np
import pytest

from evaluator import robot
from evaluator.policy import Camera, validate_action

QPOS = np.array([0, 0.39, 0, -1.96, 0, 2.36, -0.78, 0.04, 0.04])


def overhead_camera():
    # A camera at z = 1.04 looking straight down. One pixel per mm at z = 0.04.
    return Camera(
        rgb=np.zeros((160, 160, 3), dtype=np.uint8),
        depth_m=np.ones((160, 160), dtype=np.float32),
        intrinsic_cv=np.array([[1000, 0, 80], [0, 1000, 80], [0, 0, 1]]),
        extrinsic_cv=np.array([[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 1.04]]),
    )


def yaw(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def test_point_cloud_inverts_calibration_and_ignores_missing_pixels():
    camera = overhead_camera()
    camera.depth_m[5, 6] = 0
    mask = np.zeros_like(camera.depth_m, dtype=bool)
    mask[5, 6:8] = True
    np.testing.assert_allclose(robot.point_cloud(camera, mask), [[-0.0725, 0.0745, 0.04]])
    assert robot.point_cloud(camera, ~mask).shape == (160**2 - 2, 3)
    camera.depth_m.fill(0)
    assert robot.point_cloud(camera).shape == (0, 3)
    with pytest.raises(ValueError):
        robot.point_cloud(camera, np.ones((160, 160)))


def test_known_dimension_fit_recovers_center_and_yaw():
    camera = overhead_camera()
    y, x = np.indices(camera.depth_m.shape)
    center = np.array([0.015, -0.022, 0.02])
    target = yaw(np.deg2rad(28))
    xy = np.stack(((x - 79.5) / 1000, (79.5 - y) / 1000), axis=-1)
    local = (xy - center[:2]) @ target[:2, :2]
    mask = (np.abs(local[:, :, 0]) < 0.035) & (np.abs(local[:, :, 1]) < 0.02)
    pose = robot.box_pose(camera, mask, [0.07, 0.04, 0.04])
    np.testing.assert_allclose(pose[:3, 3], center, atol=0.001)
    np.testing.assert_allclose(pose[:3, :3], target, atol=0.025)
    assert robot.box_pose(camera, mask, [0.07, 0.04, 0.04], support_z=0.03) is None


def test_box_fit_abstains_for_occluded_and_missing_faces():
    camera = overhead_camera()
    y, x = np.indices(camera.depth_m.shape)
    mask = (abs(y - x) <= 2) & (abs(x - 80) <= 19)
    assert robot.box_pose(camera, mask, [0.04] * 3) is None
    assert robot.box_pose(camera, mask & False, [0.04] * 3) is None


def test_ik_recovers_reachable_poses_and_respects_joint_limits():
    target = robot.fk(QPOS + [0.15, -0.1, 0, 0.04, 0, 0, 0.09, 0, 0])
    solution = robot.ik(QPOS, target[:3, 3], target[:3, :3])
    assert solution is not None and solution.shape == (7,)
    assert (solution >= robot._LOW).all() and (solution <= robot._HIGH).all()
    result = robot.fk(solution)
    np.testing.assert_allclose(result[:3, 3], target[:3, 3], atol=0.001)
    np.testing.assert_allclose(result[:3, :3], target[:3, :3], atol=0.01)
    assert robot.ik(QPOS, [10, 0, 0]) is None


def test_bounded_motion_and_gripper_signs():
    pose = robot.fk(QPOS)
    command = robot.move(QPOS, pose[:3, 3], grip=robot.CLOSE)
    np.testing.assert_allclose(command, [0] * 6 + [-1])
    command = robot.move(QPOS, [1, -2, 1], yaw(0.05) @ pose[:3, :3])
    validate_action(command)
    np.testing.assert_allclose(command, [0.75, -0.75, 0.75, 0, 0, -0.5, 1], atol=1e-6)
    half_turn = robot.move(QPOS, pose[:3, 3], yaw(np.pi) @ pose[:3, :3])
    assert np.linalg.norm(half_turn[3:6]) == pytest.approx(0.75)
    with pytest.raises(ValueError):
        robot.gripper(-2)
    with pytest.raises(ValueError):
        robot.ik(QPOS, [0, 0, 0], np.diag([1, 1, -1]))
