"""D2 scoring fixtures stay evaluator-side. No manual motion plans or live API calls."""

import json
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import check_assembly, splits
from evaluator import protocol, robot, sandbox
from evaluator import simulator as sim
from experiments import config
from search import model, population, program
from search.repair import rules, tracking
from tests.test_search import source


def test_development_only_and_explicit_scope():
    spec = json.loads(Path("experiments/configs/assembly-probe.json").read_text())
    plan = config.build(spec)
    assert plan.summary()["budget"]["episodes"] == 10
    assert sim.ASSEMBLY not in json.loads(splits.MANIFEST.read_text())["scenes"]
    with pytest.raises(ValueError, match="development"):
        population.Config(sim.ASSEMBLY, 2, split="search")
    with pytest.raises(ValueError, match="clearance"):
        population.Config(sim.ASSEMBLY, 2, condition="clearance")
    request = model.request(sim.ASSEMBLY, 4096, repair=True)
    prompt = request["messages"][-1]["content"]
    assert "robot.landmarks(obs, 'cap')" in prompt and "1000 actions" in prompt
    assert "obj_body_id" not in prompt and "success threshold" not in prompt
    assert robot.landmarks(SimpleNamespace(cameras={}), "insert") is None


def test_assessor_requires_repeated_visible_alignment(monkeypatch):
    agent = tracking.Diagnosis(sim.ASSEMBLY)
    obs = SimpleNamespace(qpos=np.r_[np.zeros(7), 0.04, 0.04], cameras={})
    fit = {"pose": np.eye(4), "target": np.eye(4)}
    monkeypatch.setattr(tracking.vision, "landmarks", lambda *_: fit)
    agent(obs)
    assert agent.cap_monitor is None
    fit["target"][0, 3] = 0.1
    for _ in range(20):
        agent(obs)
    fit["target"][0, 3] = 0.0
    for _ in range(20):
        agent(obs)
    assert agent.cap_monitor is None
    for _ in range(20):
        agent(obs)
    report, cost = agent.finish("truncated", {})
    assert report["previous"]["object"] == "insert"
    assert report["object"] == "cap" and "clearance" not in report
    assert cost["ik_calls"] == 0
    vote = rules.review([{"seed": 1, "feedback": {"outcome": "truncated", "diagnosis": report}}])
    assert set(vote["objects"]) == {"insert", "cap"} and not vote["redirect"]


@pytest.mark.sim
def test_layout_geometry_and_score(monkeypatch):
    with closing(sim.make_env(sim.ASSEMBLY, True)) as env:
        env.reset(seed=17, options={})
        task = env.native
        assert not task._check_success()
        assert [len(getattr(task, key).contact_geoms) for key in env.layout_names] == [16, 15, 22]
        layout = env.layout()
        assert np.all(abs(layout[:, :2]) <= 0.22)
        np.testing.assert_allclose(layout[:, 2], [0.820, 0.852, 0.881])
        yaw = 2 * np.arctan2(layout[:, 6], layout[:, 3])
        assert abs(yaw[0]) <= np.pi / 4 and np.all(abs(yaw[1:] - 1.5708) <= np.pi / 2)
        data = task.sim.data
        origin = layout[0, :3].copy()

        def move(part, delta):
            data.set_joint_qpos(part.joints[0], np.r_[origin + delta, 1, 0, 0, 0])
            task.sim.forward()

        move(task.piece_1, [0, 0, 0.032])
        assert env.milestones()["first_piece_assembled"] and task.reward() == 0
        for offset in ([0, 0.0201, 0.08], [0, 0, 0.1001], [0, 0, 0.0599]):
            move(task.piece_2, offset)
            assert not task._check_success()
        move(task.piece_2, [0, 0, 0.08])
        assert task._check_success() and task.reward() == 1
        # The original first-piece predicate deliberately ignores its height.
        move(task.piece_1, [0, 0, 0.22])
        assert task._check_success()
        move(task.piece_1, [0.021, 0, 0.032])
        assert not task._check_success()
        move(task.piece_1, [0, 0, 0.032])
        for held in (task.piece_1, task.piece_2):
            monkeypatch.setattr(
                task, "_check_grasp", lambda _, geoms, obj=held: geoms == obj.contact_geoms
            )
            assert not task._check_success()


@pytest.mark.sim
def test_repeatable_observations_and_landmarks_in_isolation():
    with closing(sim.make_env(sim.ASSEMBLY, False)) as env:
        obs, _ = env.reset(seed=17, options={})
        reset = protocol.encode(obs, False)
        initial = sim.state_hash(env)
        layout = env.layout()
        layout[:, :3] -= env.native.table_offset
        assert env.native.use_camera_obs and not env.options["use_object_obs"]
        for i, part in enumerate(("insert", "cap"), start=1):
            fit = robot.landmarks(obs, part)
            assert fit["axis_known"] and fit["target"] is not None
            for key, index in (("pose", i), ("target", 0)):
                mm, degrees = check_assembly.errors(
                    fit[key], layout[index], np.pi if index else np.pi / 2
                )
                assert mm < 4 and degrees < 3
        env.reset(seed=23, options={})
        again, _ = env.reset(seed=17, options={})
        assert protocol.encode(again, False) == reset
        assert sim.state_hash(env) == initial
        code = program.validate(
            source(
                "mem['cap'] = robot.landmarks(obs, 'cap')['pose']\n"
                "    return robot.gripper(robot.OPEN), True"
            )
        )
        phases = []
        ep = sandbox.run_candidate(env, code.source, seed=17, max_steps=4, phases=phases)
        assert phases == [0, 1, 2, 3] and ep.outcome == "step_limit"
