"""Handwritten worker integration check for StackCube-v1. Excluded from search."""

import numpy as np

from evaluator import robot

targets = None


def locate(obs, channel):
    for name in ("base_camera", "hand_camera"):
        camera = obs.cameras[name]
        rgb = camera.rgb.astype(float)
        primary = rgb[:, :, channel]
        others = np.delete(rgb, channel, axis=2).max(axis=2)
        mask = (primary > 80) & (primary > 1.6 * others)
        pose = robot.box_pose(camera, mask, [0.04] * 3)
        if pose is not None:
            return pose
    return None


def plan(obs):
    centers = []
    for channel in (0, 1):
        pose = locate(obs, channel)
        if pose is None or robot.ik(obs.qpos, pose[:3, 3]) is None:
            return
        centers.append(pose[:2, 3])
    source, target = centers
    for xy, z, grip, ticks in (
        (source, 0.11, robot.OPEN, 7),
        (source, 0.021, robot.OPEN, 6),
        (source, 0.021, robot.CLOSE, 4),
        (source, 0.14, robot.CLOSE, 6),
        (target, 0.14, robot.CLOSE, 9),
        (target, 0.067, robot.CLOSE, 5),
        (target, 0.067, robot.OPEN, 4),
        (target, 0.16, robot.OPEN, 9),
    ):
        for _ in range(ticks):
            yield [*xy, z], grip


def act(obs):
    global targets
    if targets is None:
        targets = plan(obs)
    waypoint = next(targets, None)
    if waypoint is None:
        return robot.gripper(robot.OPEN)
    position, grip = waypoint
    return robot.move(obs.qpos, position, grip=grip)
