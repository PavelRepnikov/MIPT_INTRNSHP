"""Public observations, numerical routing, calibration controls and single-run dispatch."""

from dataclasses import asdict

import numpy as np
import pytest

from evaluator import protocol
from joint import design as primary
from joint.policy import BOUNDS, INCUMBENT, START, Recipe
from joint.route import design, geometry, run, tree
from joint.route.__main__ import demo
from search import logs


def test_measurement_from_public_frame_only(monkeypatch):
    x = np.eye(4)
    face = np.eye(4)
    face[:3, 3] = [0.1, 0, 0.03]
    target = face.copy()
    target[1, 3] = 0.02
    lm = {"half": np.array([0.114, 0.019, 0.019]), "pose": x, "face": face, "target": target}
    monkeypatch.setattr(geometry.robot, "landmarks", lambda obs, task: lm)
    observed = geometry.geometry(object())
    assert observed == [2280, 380, 0, 0, 0, 1020, 300, 200]
    lm["target"] = None
    monkeypatch.setattr(geometry.robot, "peg_opening", lambda *a, **kw: target)
    assert geometry.geometry(object()) == observed
    lm["face"] = None
    assert geometry.geometry(object()) == [0] * 8


def test_inclusive_split_and_maximum_source_size():
    values = [3, 7, 0, 1]
    assert geometry.route(values, [0, 0, 0, 7]) == 0
    assert geometry.route(values, [0, 0, 0, 8]) == 1
    recipes = [{k: spec[i % 2] for k, spec in BOUNDS.items()} for i in range(10)]
    raw = geometry.deploy([1, 0, [0, 0, 0, 1], [0, 0, 2, 3]], recipes)
    assert len(raw) <= protocol.MAX_SOURCE
    assert raw.count(b"_phases = _library[route(_tree, geometry(obs))]") == 1
    assert raw.count(b"def perceive_") == 4
    assert b"layout_hash" not in raw and b"state_hashes" not in raw and b".unwrapped" not in raw


@pytest.mark.parametrize(
    "bad",
    [
        True,
        -1,
        10,
        [0, 0, 1],
        ["x", 0, 1, 2],
        [8, 0, 1, 2],
        [0, 1.5, 1, 2],
        [0, "code", 1, 2],
        [0, 1, 1, [1, 1, 1, [2, 1, 1, 2]]],
    ],
)
def test_route_compiler_rejects_bad_model(bad):
    with pytest.raises(ValueError):
        geometry.deploy(bad, [asdict(INCUMBENT)] * 10)


def training():
    x = np.zeros((256, 8), dtype=int)
    x[:, 0] = np.arange(256)
    x[:, 1] = (np.arange(256) // 16) % 2
    y = np.zeros((256, 2, 3), dtype=int)
    y[:128, 0, 0] = 1
    y[128:, 1, 0] = 1
    y[:, :, 2] = y[:, :, 0] * 95
    return x, y


def test_prefers_shallower_solution_on_equal_validation():
    x, y = training()
    outcome = tree.learn(x, y)
    assert outcome["fixed"] == 0 and outcome["depth"] == 1
    assert outcome["tree"] == [0, 127, 0, 1]
    assert outcome["candidates"][0]["fit"]["wins"] == 128
    assert outcome["candidates"][1]["fit"]["wins"] == 256


def test_can_discover_two_level_interaction_with_neutral_first_split():
    x, y = training()
    y[x[:, 1] == 1] = y[x[:, 1] == 1, ::-1]
    outcome = tree.learn(x, y)
    assert outcome["depth"] == 2
    assert outcome["candidates"][2]["fit"]["wins"] == 256
    assert outcome["candidates"][2]["held"]["wins"] > 248
    assert len(geometry.leaves(outcome["tree"], len(y[0]))) == 2


def test_no_split_for_spurious_win_or_tiny_leaf():
    x, y = training()
    y[:] = 0
    y[:2, 1, 0] = 1
    y[32:, 0, 0] = 1
    assert tree.fit(x, y, 2).tree == 0
    y[:30, 1, 0] = 1
    assert tree.fit(x, y, 2).tree == [0, 31, 1, 0]


def test_constant_considers_faults_then_time():
    x, y = training()
    x[:] = 0
    y[255, 0, 1] = 1
    assert tree.fit(x, y, 2).tree == 1
    y[255, 0, 1] = 0
    y[128:, 1, 2] = 94
    assert tree.fit(x, y, 0).tree == 1


def test_panel_disjoint_from_other_searches_but_test_shared():
    plan = logs.read(primary.LOCK)["plan"]
    additional = design.panels(plan)
    fresh = primary.panels(additional, "search")
    assert len(fresh) == 256
    for stage in primary.STAGES:
        assert set(fresh).isdisjoint(primary.panels(plan, stage))
    assert additional["assessment"] == plan["assessment"]


def test_trial_signatures_allow_clock_variation_only():
    def signature(seconds=1, actions=None):
        return run.signature(
            {
                "result": {
                    "episode": {
                        "elapsed_s": seconds,
                        "policy_s": seconds / 2,
                        "actions": actions,
                        "seed": 5,
                        "outcome": "truncated",
                    }
                }
            }
        )

    assert signature() == signature(7)
    assert signature() != signature(actions=[1])


def test_library_is_bound_to_actual_sources():
    from evaluator import sandbox
    from joint.policy import controller

    recipes = [Recipe(rear_pct=START.rear_pct + i) for i in range(10)]
    rows = [
        {"slot": i, "recipe": asdict(r), "policy": sandbox.identifier(controller(r))}
        for i, r in enumerate(recipes)
    ]
    assert len(design.library(rows)) == 10
    rows[3]["recipe"]["rear_pct"] = 31
    with pytest.raises(ValueError):
        design.library(rows)


@pytest.mark.sim
def test_dispatch_runs_at_reset_in_a_single_program(tmp_path):
    demo(tmp_path)
