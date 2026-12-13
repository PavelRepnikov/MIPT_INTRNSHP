"""Integration checks with the real ManiSkill tasks. Run with pytest -m sim."""

import numpy as np
import pytest

from evaluator import recording, simulator
from evaluator.diagnostic import RGBDCheck
from evaluator.policy import Smoke, hold
from evaluator.rollout import run_episode

pytestmark = pytest.mark.sim


@pytest.fixture(params=list(simulator.HORIZONS))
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


@pytest.mark.parametrize("task", simulator.HORIZONS)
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
