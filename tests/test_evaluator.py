"""Contract tests independent of the simulator, graphics driver and CUDA."""

import signal
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import __main__ as cli
from evaluator import recording, simulator
from evaluator.diagnostic import RGBDCheck
from evaluator.policy import Smoke, hold
from evaluator.rollout import run_episode, validate_action


def raw_observation():
    return {
        "agent": {"qpos": np.zeros((1, 9)), "qvel": np.zeros((1, 9)), "hidden": 1},
        "extra": {"cubeA_pose": "private", "goal": "private"},
    }


class Environment:
    """Small deterministic double with high rewards even on failure."""

    spec = SimpleNamespace(id="StackCube-v1")

    def __init__(self, *, stop=100, success=False, truncated=False):
        self.unwrapped = self
        self.stop, self.success, self.truncated = stop, success, truncated
        self.cubeA = SimpleNamespace(pose=SimpleNamespace(raw_pose=np.zeros((1, 7))))
        self.cubeB = SimpleNamespace(pose=SimpleNamespace(raw_pose=np.zeros((1, 7))))

    def reset(self, seed, options):
        assert options == {"reconfigure": True}
        self.state = np.array([seed, 0.0, 0.0])
        self.cubeA.pose.raw_pose[0, 0] = seed
        return raw_observation(), {"reconfigure": True}

    def step(self, action):
        assert action.shape == (7,) and action.dtype == np.float32
        self.state[1] += 1
        self.state[2] += action.sum()
        done = self.state[1] == self.stop
        info = {"success": np.array([done and self.success]), "hidden": "private"}
        return raw_observation(), 999, np.array([done]), np.array([self.truncated]), info

    def get_state(self):
        return self.state


def test_allowlist_is_independent_of_simulator_memory():
    raw = raw_observation()
    size = simulator.RESOLUTION
    raw["sensor_data"] = {
        name: {
            "rgb": np.zeros((1, size, size, 3), dtype=np.uint8),
            "depth": np.full((1, size, size, 1), 1234, dtype=np.int16),
            "segmentation": "private",
        }
        for name in (*simulator.CAMERAS, "spectator")
    }
    raw["sensor_param"] = {
        name: {
            "intrinsic_cv": np.eye(3)[None],
            "extrinsic_cv": np.eye(3, 4)[None],
            "other": "private",
        }
        for name in simulator.CAMERAS
    }
    observation = simulator.observe(raw, physics_only=False)
    assert set(vars(observation)) == {"qpos", "qvel", "cameras"}
    assert tuple(observation.cameras) == simulator.CAMERAS
    camera = observation.cameras["base_camera"]
    assert set(vars(camera)) == {"rgb", "depth_m", "intrinsic_cv", "extrinsic_cv"}
    assert camera.depth_m.shape == (size, size)
    assert camera.depth_m[0, 0] == pytest.approx(1.234)
    camera.rgb.fill(77)
    observation.qpos.fill(77)
    assert not raw["sensor_data"]["base_camera"]["rgb"].any()
    assert not raw["agent"]["qpos"].any()
    assert simulator.observe(raw, physics_only=True).cameras == {}


@pytest.mark.parametrize(
    "kwargs, expected, steps",
    [
        ({}, "step_limit", 3),
        ({"stop": 1}, "terminated", 1),
        ({"truncated": True}, "truncated", 1),
        ({"stop": 1, "success": True, "truncated": True}, "success", 1),
        ({"stop": 3, "success": True}, "success", 3),
    ],
)
def test_native_success_and_stop_rules(kwargs, expected, steps):
    frames = []
    ep = run_episode(
        Environment(**kwargs),
        Smoke(),
        seed=42,
        max_steps=3,
        physics_only=True,
        on_frame=frames.append,
    )
    assert ep.outcome == expected
    assert ep.success == (expected == "success")
    assert len(ep.actions) == steps
    assert len(ep.state_hashes) == len(frames) == steps + 1


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        np.zeros(6),
        np.zeros((1, 7)),
        [np.nan] * 7,
        [np.inf] * 7,
        [1.01] * 7,
        [-1.01] * 7,
        [True] * 7,
        ["0"] * 7,
        np.zeros(7, dtype=complex),
    ],
)
def test_bad_action_consumes_episode_without_stepping(invalid):
    with pytest.raises(ValueError):
        validate_action(invalid)
    ep = run_episode(Environment(), lambda obs: invalid, seed=3, physics_only=True)
    assert ep.outcome == "invalid_action" and not ep.actions and not ep.success


def test_timeout_and_exception_do_not_poison_next_episode():
    def broken(obs):
        raise RuntimeError("sensitive exception data")

    env = Environment()
    previous = signal.getsignal(signal.SIGALRM)
    timed = run_episode(
        env, lambda obs: time.sleep(2), seed=42, policy_timeout_s=0.02, physics_only=True
    )
    assert timed.outcome == "policy_timeout" and timed.elapsed_s < 1
    assert signal.getsignal(signal.SIGALRM) == previous
    error = run_episode(env, broken, seed=42, physics_only=True)
    assert error.outcome == "policy_error" and error.error_type == "RuntimeError"
    assert "sensitive" not in repr(error)
    assert run_episode(env, hold, seed=42, max_steps=1, physics_only=True).outcome == "step_limit"


def test_replay_checks_every_state_and_flags(tmp_path, monkeypatch):
    metadata = {"settings": simulator.settings(True)}
    monkeypatch.setattr(simulator, "metadata", lambda *_: metadata)
    env = Environment()
    original = run_episode(env, Smoke(), seed=3, max_steps=4, physics_only=True)
    path = tmp_path / "test.json"
    recording.save(path, original, metadata, "smoke", 5)
    ep, saved_metadata = recording.read(path)
    assert ep == original
    recording.replay(env, ep, saved_metadata)
    ep.state_hashes[2] = "wrong"
    with pytest.raises(ValueError, match="step 2"):
        recording.replay(env, ep, saved_metadata)
    ep.state_hashes = original.state_hashes
    ep.truncated = True
    with pytest.raises(ValueError, match="termination"):
        recording.replay(env, ep, saved_metadata)


def test_seeds_and_budget_limits():
    env = Environment()
    for seed, steps in [(-1, 3), (2**32, 3), (0, 0), (0, 51)]:
        with pytest.raises(ValueError):
            run_episode(env, hold, seed=seed, max_steps=steps, physics_only=True)


def test_run_and_verify_cli(tmp_path, monkeypatch, capsys):
    import json

    directory = tmp_path / "run"
    metadata = {"settings": simulator.settings(True)}
    monkeypatch.setattr(simulator, "metadata", lambda *_: metadata)

    def fake_env(task, physics_only):
        assert task == "StackCube-v1" and physics_only
        env = Environment(stop=3, success=True)
        env.close = lambda: None
        return env

    monkeypatch.setattr(simulator, "make_env", fake_env)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluator",
            "run",
            "--tasks",
            "StackCube-v1",
            "--physics-only",
            "--seeds",
            "0",
            "7",
            "--output",
            str(directory),
        ],
    )
    cli.main()
    summary_path = directory / "summary.json"
    summary = json.loads(summary_path.read_text())
    task = summary["tasks"]["StackCube-v1"]
    assert task["success_rate"] == 1 and task["distinct_layouts"] == 2 and task["steps"] == 6
    with pytest.raises(SystemExit):
        cli.main()  # cannot overwrite an existing run
    monkeypatch.setattr(sys, "argv", ["evaluator", "replay", str(directory)])
    cli.main()
    assert capsys.readouterr().out.count("Verified StackCube-v1") == 2
    summary_path.write_text(json.dumps({**summary, "policy": "hold"}))
    with pytest.raises(SystemExit):
        cli.main()
    assert "Policy mismatch" in capsys.readouterr().err
    summary_path.write_text(json.dumps({**summary, "seeds": [0, 0]}))
    with pytest.raises(SystemExit):
        cli.main()
    assert "Duplicate seeds" in capsys.readouterr().err
    task["steps"] += 1
    summary_path.write_text(json.dumps(summary))
    with pytest.raises(SystemExit):
        cli.main()
    assert "Summary does not match" in capsys.readouterr().err


@pytest.mark.parametrize("flags", [["--policy", "rgbd-check"], ["--video"]])
def test_physics_only_rejects_camera_options_before_start(tmp_path, monkeypatch, capsys, flags):
    directory = tmp_path / "run"
    monkeypatch.setattr(
        sys, "argv", ["evaluator", "run", "--output", str(directory), "--physics-only", *flags]
    )
    with pytest.raises(SystemExit):
        cli.main()
    assert "requires RGB-D rendering" in capsys.readouterr().err
    assert not directory.exists()


def test_rgbd_check_holds_when_no_colors_are_visible():
    camera = SimpleNamespace(rgb=np.zeros((4, 4, 3)), depth_m=np.ones((4, 4)))
    obs = SimpleNamespace(cameras={"base_camera": camera})
    policy = RGBDCheck(pyramid=True)
    for _ in range(2):
        np.testing.assert_array_equal(policy(obs), hold(obs))


def test_interrupted_video_is_not_published_or_overwritten(tmp_path, monkeypatch):
    import imageio_ffmpeg

    def writer(filename, *args, **kwargs):
        from pathlib import Path

        Path(filename).write_bytes(b"partial")
        yield

    monkeypatch.setattr(imageio_ffmpeg, "write_frames", writer)
    env = SimpleNamespace(unwrapped=SimpleNamespace(control_freq=20))
    path = tmp_path / "output.mp4"
    with pytest.raises(RuntimeError, match="renderer"), recording.video(env, path):
        raise RuntimeError("renderer failed")
    assert not path.exists()
    assert (tmp_path / "output.partial.mp4").read_bytes() == b"partial"
    with pytest.raises(FileExistsError), recording.video(env, path):
        pytest.fail("A previous recording would be overwritten")


def test_replay_failed_callback_only_checks_the_executed_actions(monkeypatch):
    metadata = {"settings": simulator.settings(True)}
    monkeypatch.setattr(simulator, "metadata", lambda *_: metadata)
    env = Environment()
    first_action = iter([np.zeros(7)])
    episode = run_episode(env, lambda _: next(first_action), seed=12, physics_only=True)
    assert episode.outcome == "policy_error" and len(episode.actions) == 1
    recording.replay(env, episode, metadata)
    episode.layout_hash = "different"
    with pytest.raises(ValueError, match="layout"):
        recording.replay(env, episode, metadata)


def test_missing_native_success_is_an_infrastructure_error(monkeypatch):
    env = Environment()
    monkeypatch.setattr(env, "step", lambda _: (raw_observation(), 1, True, False, {}))
    with pytest.raises(KeyError, match="success"):
        run_episode(env, hold, seed=5, physics_only=True)


def test_missing_depth_does_not_fall_back_to_privileged_state():
    raw = raw_observation()
    raw["sensor_data"] = {"base_camera": {"rgb": np.zeros((1, 256, 256, 3), dtype=np.uint8)}}
    raw["sensor_param"] = {"base_camera": {}}
    with pytest.raises(KeyError, match="depth"):
        simulator.observe(raw, physics_only=False)
