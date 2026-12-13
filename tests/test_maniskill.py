"""Integration checks with the real ManiSkill tasks. Run with pytest -m sim."""

from pathlib import Path

import numpy as np
import pytest

from evaluator import recording, robot, sandbox, simulator
from evaluator.diagnostic import RGBDCheck
from evaluator.policy import Smoke, hold
from evaluator.rollout import run_episode

pytestmark = pytest.mark.sim


@pytest.fixture(params=simulator.WARMUPS)
def env(request):
    instance = simulator.make_env(request.param, physics_only=False)
    try:
        yield instance
    finally:
        instance.close()


def test_layout_reproducibility_and_replay(env, tmp_path):
    import imageio_ffmpeg

    frames = []
    video_path = tmp_path / "test.mp4"
    with recording.video(env, video_path) as capture:

        def record(obs):
            capture(obs)
            frames.append(obs)

        episode = run_episode(env, Smoke(), seed=42, max_steps=5, on_frame=record)

    assert episode.outcome == "step_limit"
    assert len(frames) == 6
    frame_count, _ = imageio_ffmpeg.count_frames_and_secs(str(video_path))
    assert frame_count == len(frames)
    for camera in frames[0].cameras.values():
        assert camera.depth_m.max() > 0
        assert np.ptp(camera.rgb) > 0
        assert camera.intrinsic_cv[0, 0] > 0
    assert not np.array_equal(frames[0].qpos, frames[-1].qpos)
    assert not np.array_equal(
        frames[0].cameras["hand_camera"].extrinsic_cv,
        frames[-1].cameras["hand_camera"].extrinsic_cv,
    )

    other = run_episode(env, hold, seed=43, max_steps=1)
    assert episode.layout_hash != other.layout_hash
    repeated = run_episode(env, Smoke(), seed=42, max_steps=5)
    assert repeated.layout_hash == episode.layout_hash
    assert repeated.state_hashes == episode.state_hashes

    meta = simulator.metadata(env, physics_only=False)
    path = tmp_path / "episode.json"
    recording.save(path, episode, meta, "smoke", 5)
    recording.replay(env, *recording.read(path))


def test_reset_randomizes_geometry_and_sets_robot_base(env):
    """Inspect private state only here to check what the layout digests represent."""
    layouts = []
    for seed in (42, 43):
        env.reset(seed=seed, options={"reconfigure": True})
        base = env.unwrapped
        np.testing.assert_allclose(
            simulator.array(base.agent.robot.pose.p)[0], [-0.615, 0, 0], atol=1e-6
        )
        cubes = [base.cubeA, base.cubeB]
        if env.spec.id == "StackPyramid-v1":
            cubes.append(base.cubeC)
        poses = np.stack([simulator.array(cube.pose.raw_pose)[0] for cube in cubes])
        np.testing.assert_allclose(poses[:, 2], 0.02, atol=1e-5)
        layouts.append(poses)
    first, second = layouts
    assert (np.linalg.norm(first[:, :2] - second[:, :2], axis=1) > 0.001).all()
    # Absolute dot product treats q and -q as the same rotation.
    assert (np.abs((first[:, 3:] * second[:, 3:]).sum(axis=1)) < 0.99999).all()


@pytest.mark.parametrize("task", (*simulator.WARMUPS, simulator.PEG, simulator.PROCEDURAL))
def test_native_horizon(task):
    env = simulator.make_env(task, physics_only=True)
    try:
        episode = run_episode(env, hold, seed=10, physics_only=True)
        assert not episode.success and not episode.terminated
        assert episode.outcome == "truncated" and episode.truncated
        assert len(episode.actions) == simulator.HORIZONS[task]
        recording.replay(env, episode, simulator.metadata(env, physics_only=True))
    finally:
        env.close()


def test_rgbd_success_from_native_reset(env):
    policy = RGBDCheck(pyramid=env.spec.id == "StackPyramid-v1")
    episode = run_episode(env, policy, seed=0)
    assert episode.success and episode.terminated and not episode.truncated
    assert 1 < len(episode.actions) < episode.limit
    recording.replay(env, episode, simulator.metadata(env, physics_only=False))


def test_sensor_geometry_and_worker_motion(env):
    """Only this evaluator-side test compares sensor estimates to private poses."""
    poses = []

    def check(obs):
        actual = simulator.array(env.unwrapped.agent.tcp.pose.to_transformation_matrix())[0]
        np.testing.assert_allclose(robot.fk(obs.qpos), actual, atol=1e-5)
        if not poses:
            camera = obs.cameras["base_camera"]
            red, green, blue = camera.rgb.astype(float).transpose(2, 0, 1)
            mask = (red > 80) & (red > 1.6 * np.maximum(green, blue))
            estimate = robot.box_pose(camera, mask, [0.04] * 3)
            cube = simulator.array(env.unwrapped.cubeA.pose.to_transformation_matrix())[0]
            assert estimate is not None
            assert np.linalg.norm(estimate[:3, 3] - cube[:3, 3]) < 0.005
            # Compare axes up to the cube's fourfold rotational symmetry.
            alignment = np.abs(cube[:2, :2].T @ estimate[:2, 0])
            assert alignment.max() > np.cos(np.deg2rad(10))
        poses.append(actual.copy())

    source = b"""
target = None
def act(obs):
    global target
    if target is None:
        pose = robot.fk(obs.qpos)
        c, s = np.cos(0.08), np.sin(0.08)
        rotation = np.array([[c,-s,0],[s,c,0],[0,0,1]]) @ pose[:3,:3]
        target = (pose[:3,3] + [0.02,0.01,-0.025], rotation)
    return robot.move(obs.qpos, *target)
"""
    ep = sandbox.run_candidate(env, source, seed=0, max_steps=10, on_frame=check)
    assert ep.outcome == "step_limit"
    change = poses[-1][:3, 3] - poses[0][:3, 3]
    np.testing.assert_allclose(change, [0.02, 0.01, -0.025], atol=0.002)
    delta = poses[-1][:3, :3] @ poses[0][:3, :3].T
    assert np.arctan2(delta[1, 0], delta[0, 0]) == pytest.approx(0.08, abs=0.005)


@pytest.mark.parametrize("seed", [0, 3])
def test_isolated_stacking_and_replay(seed):
    # Seed 3 also exercises wrist-camera recovery on the development GPU.
    source = (Path(__file__).parents[1] / "examples/stack_cube.py").read_bytes()
    instance = simulator.make_env("StackCube-v1", False)
    try:
        ep = sandbox.run_candidate(instance, source, seed=seed)
        assert ep.success and ep.terminated
        recording.replay(instance, ep, simulator.metadata(instance, physics_only=False))
    finally:
        instance.close()


def test_native_success_from_controlled_fixture(env, monkeypatch):
    """Test only the scorer on a preassembled stack. Never part of an evaluation run."""
    import sapien

    base = env.unwrapped
    initialize = base._initialize_episode

    def initialize_stack(env_idx, options):
        initialize(env_idx, options)
        if env.spec.id == "StackCube-v1":
            base.cubeA.set_pose(sapien.Pose([0, 0, 0.06]))
            base.cubeB.set_pose(sapien.Pose([0, 0, 0.02]))
        else:
            base.cubeA.set_pose(sapien.Pose([0, -0.022, 0.02]))
            base.cubeB.set_pose(sapien.Pose([0, 0.022, 0.02]))
            base.cubeC.set_pose(sapien.Pose([0, 0, 0.06]))

    monkeypatch.setattr(base, "_initialize_episode", initialize_stack)
    episode = run_episode(env, hold, seed=10, max_steps=10)
    assert episode.success and episode.terminated
    assert not episode.truncated
    assert len(episode.actions) < episode.limit
