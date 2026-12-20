"""Verify the common program, physical conventions and public feedback."""

import ast
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from cross import calibration, geometry, motion, program, signals
from evaluator import protocol, robot, sandbox
from evaluator import simulator as sim
from search import logs


@pytest.mark.parametrize("task", program.TASKS)
def test_mount_observations_and_standalone_worker(task):
    calibration.validate(task, logs.read(calibration.FILE)[task])
    genes = program.genome(task)
    raw = program.compile_program(task, genes)
    assert 0 < len(raw) <= protocol.MAX_SOURCE
    tree = ast.parse(raw)
    assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            assert node.id not in {"evaluator", "sim", "env", "milestones", "seed"}
    assert 0 < program.length(task) <= sim.HORIZONS[program.TASKS[task]]
    assert raw == program.compile_program(task, [dict(reversed(p.items())) for p in genes])
    assert b"seed" not in raw and b"milestone" not in raw


@pytest.mark.parametrize(
    "patch",
    [
        {"x": True},
        {"y": 2.0},
        {"look": -1},
        {"fake": 0},
        {"yaw": 51},
        {"along": -91},
        {"bridge": 4},
        {"tempo": 999},
    ],
)
def test_program_rejects_bad_values(patch):
    with pytest.raises(ValueError):
        program.compile_program("kits", program.genome("kits", **patch))


def test_sensor_axis_is_in_the_tool_frame():
    for k in range(3):
        tcp = geometry.pose([0.0, 0.11, 0.03], geometry.turn(0.71, k))
        pads = [(tcp @ np.array([0.032 * s, 0.0, 0.0, 1.0]))[:3] for s in (-1, 1)]
        assert np.allclose(calibration.tcp_axis(tcp, pads), [1, 0, 0])


def test_plan_closes_across_the_fin_and_both_handles():
    obs = SimpleNamespace(qpos=np.array([0.0, 0.0, 0.0, -2.0, 0.0, 2.0, 0.8, 0.04, 0.04]))
    for part in ("insert", "frame", "wrench"):
        scene = {
            "base": np.eye(4),
            "arm": np.array([[0, 0, 0.2], [0, 0.09, 0.2]]),
            part: {"pose": np.eye(4)},
        }
        interface = geometry.interface(part, scene)
        plan = motion.choose(robot.OSC, obs, "osc", interface, program.ORIGINAL, True)
        intended = [1.0, 0.0, 0.0] if part == "insert" else [0.0, 1.0, 0.0]
        assert np.allclose(abs(plan["pick"][:3, 0]), intended)
        assert np.allclose(plan["pick"][:3, 2], [0, 0, -1])
        if part == "frame":
            tip = plan["goal"] @ np.array([0.18695, 0.0, 0.0, 1.0])
            assert np.allclose(tip[:3], [0, 0, -0.148])
        if part == "wrench":
            eye = plan["goal"] @ np.array([0.09353, 0.0, 0.0, 1.0])
            assert np.allclose(eye[:3], [0, 0.05, 0.2])


def test_corresponding_frames_and_angle_ambiguity():
    for theta in (0.0, -0.91, 0.72, np.pi):
        obj = geometry.pose([0.2, 0.7, -0.1], geometry.turn(theta))
        assert np.allclose(geometry.inverse(obj) @ obj, np.eye(4))
        for t in (0.0, 0.25, 0.5, 1.0):
            r = motion.rotpath(np.eye(3), obj[:3, :3], t)
            assert np.allclose(r.T @ r, np.eye(3))
            assert motion.angle(r) == pytest.approx(abs(theta) * t, abs=1e-6)
    assert len(geometry.symmetry(np.eye(4), 1)) == 4
    assert len(geometry.symmetry(np.eye(4), 2)) == 2
    assert len(geometry.symmetry(np.eye(4), 4)) == 1
    assert geometry.interface("frame", {}) is None


def test_face_choices_and_mating_reference():
    grid = np.array([[True, False], [True, True], [True, False]])
    pads = geometry.kit_pads(grid)
    assert len(pads) == sum(grid.shape)
    assert all(0.0 < width < 0.08 for _, _, width, _ in pads)
    plan = {"normal": motion.UP, "target": np.eye(4), "goal": np.eye(4), "depth": 0.040}
    g = {**program.ORIGINAL, "lead": 8, "release": 0}
    assert np.allclose(motion.target(plan, g), np.eye(4))
    assert np.allclose(motion.ready(plan, g)[:3, 3], [0.0, 0.008, 0.060])


def readings():
    return {
        "width": 30,
        **{
            phase: {"min_rad": 0.55, "deg": 2.0, "gap": 30.0, "delta": [0.0, 0.0, 0.1]}
            for phase in motion.STEPS[1:]
        },
    }


def test_feedback_uses_no_private_events_and_tracks_failures_across_operations():
    a, b = readings(), readings()
    a["park"]["min_rad"] = 0.005
    b["reach"]["delta"] = [23, 0, 4]
    b["close"]["gap"] = 0
    f = signals.feedback([a, b], "step_limit")
    assert (f.operation, f.failure, f.limit) == (1, "reach", True)
    b["reach"]["delta"] = [0, 0, 0]
    assert signals.feedback([a, b], "truncated").failure == "pinch"
    assert signals.feedback([a, b], "success").progress == 1000
    assert signals.feedback([a, b], "policy_timeout").fault
    assert signals.feedback([{}, {}], "truncated").progress == 0
    a["visible"] = False
    assert signals.feedback([a, b], "truncated").operation == 0
    a["visible"] = True
    assert signals.feedback([a, b], "truncated").operation == 1


@pytest.mark.sim
@pytest.mark.parametrize(("key", "seed"), [("kits", 7), ("assembly", 17), ("hang", 17)])
def test_reference_and_sandbox_actions_agree_at_every_step(key, seed):
    genes = program.genome(key)
    observer = signals.Observer(key, genes)
    with closing(sim.make_env(program.TASKS[key], False)) as env:
        ep = sandbox.run_candidate(
            env,
            program.compile_program(key, genes),
            seed=seed,
            max_steps=program.length(key),
            on_frame=observer,
        )
    observer.verify(ep.actions)
    result = signals.feedback(observer.readings, ep.outcome)
    assert not result.fault and result.win == ep.success
    if key == "hang":
        assert {"assembled", "tool_lifted"} <= set(ep.milestones)
        assert result.operation == 1 and result.failure == "release"
        assert observer.readings[1]["lift"]["gap"] > 20
    else:
        assert ep.success
