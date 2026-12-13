"""Verify the complete public observation and prompt surfaces."""

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import __main__ as cli
from evaluator import protocol, sandbox, simulator
from evaluator.prompts import policy_prompt
from tests.fakes import Environment


def example_obs():
    n = protocol.RESOLUTION
    cameras = {}
    for i, name in enumerate((*protocol.CAMERAS, "spectator"), start=1):
        cameras[name] = SimpleNamespace(
            rgb=np.full((n, n, 3), i, dtype=np.uint8),
            depth_m=np.full((n, n), i / 4, dtype=np.float32),
            intrinsic_cv=i * np.eye(3),
            extrinsic_cv=i * np.eye(3, 4),
            segmentation=b"private-canary",
        )
    return SimpleNamespace(
        qpos=np.arange(9),
        qvel=np.arange(9) + 10,
        cameras=cameras,
        seed=456,
        info="private-canary",
        extra={"cubeA_pose": "private-canary"},
        env=object(),
        state_hash="private-canary",
    )


def test_wire_is_exactly_numeric_sensor_data():
    obs = example_obs()
    expected = np.arange(9, dtype="<f4").tobytes() + np.arange(10, 19, dtype="<f4").tobytes()
    assert protocol.encode(obs, True) == expected
    assert protocol.frame_size(True) == len(expected) == 72
    assert protocol.decode(expected, True).cameras == {}
    for name in ("base_camera", "hand_camera"):
        camera = obs.cameras[name]
        expected += camera.rgb.tobytes()
        for field in (camera.depth_m, camera.intrinsic_cv, camera.extrinsic_cv):
            expected += field.astype("<f4").tobytes()
    payload = protocol.encode(obs, False)
    assert payload == expected
    assert len(payload) == protocol.frame_size(False) == 917744
    restored = protocol.decode(payload, False)
    assert set(vars(restored)) == {"qpos", "qvel", "cameras"}
    assert tuple(restored.cameras) == ("base_camera", "hand_camera")
    for name, camera in restored.cameras.items():
        assert set(vars(camera)) == {"rgb", "depth_m", "intrinsic_cv", "extrinsic_cv"}
        for key, array in vars(camera).items():
            np.testing.assert_array_equal(array, getattr(obs.cameras[name], key))
            assert not array.flags.writeable
    with pytest.raises(ValueError):
        protocol.decode(payload + b"hidden", False)
    with pytest.raises(ValueError):
        protocol.decode(payload[:-1], False)


def test_camera_interface_inside_real_worker(monkeypatch):
    obs = example_obs()
    monkeypatch.setattr(simulator, "observe", lambda *_: obs)
    source = b"""
def act(obs):
    assert set(vars(obs)) == {"qpos", "qvel", "cameras"}
    assert set(obs.cameras) == {"base_camera", "hand_camera"}
    for i, key in enumerate(("base_camera", "hand_camera"), 1):
        camera = obs.cameras[key]
        assert set(vars(camera)) == {"rgb","depth_m","intrinsic_cv","extrinsic_cv"}
        assert camera.rgb[2,3,0] == i and camera.depth_m[5,7] == i/4
        assert not camera.rgb.flags.writeable
    return robot.gripper(robot.OPEN)
"""
    ep = sandbox.run_candidate(Environment(), source, seed=456, max_steps=2)
    assert ep.outcome == "step_limit" and len(ep.actions) == 2


def test_timeout_interrupts_writer_when_worker_stops_consuming_frames(monkeypatch):
    obs = example_obs()
    monkeypatch.setattr(simulator, "observe", lambda *_: obs)
    ep = sandbox.run_candidate(Environment(), b"while True: pass", seed=5, policy_timeout_s=0.1)
    assert ep.outcome == "policy_timeout" and not ep.actions


@pytest.mark.parametrize("task", simulator.HORIZONS)
def test_prompt_only_selects_fixed_public_text(task, monkeypatch, capsys):
    before = policy_prompt(task)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy-credential")
    monkeypatch.setattr(sys, "argv", ["evaluator", "prompt", "--task", task])
    cli.main()
    assert before == capsys.readouterr().out
    assert "act(obs)" in before and "robot.ik" in before and "depth_m" in before
    for private in (
        "dummy-credential",
        "DEEPSEEK_API_KEY",
        "state_hash",
        "layout_hash",
        "seed",
        "cubeA_pose",
        "segmentation",
        "get_state",
        "reward",
        "simulator",
        "private-canary",
    ):
        assert private not in before
    for bad in (task + "\nprivate-canary", {"task": task}, example_obs()):
        with pytest.raises(ValueError, match="Unknown public task"):
            policy_prompt(bad)
