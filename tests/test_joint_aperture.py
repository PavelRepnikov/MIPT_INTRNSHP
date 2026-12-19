"""The learned estimator can change a missing target only, with no simulator reads."""

from dataclasses import asdict, astuple
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import robot
from joint.aperture import design as d
from joint.aperture import fit, run
from joint.aperture.__main__ import demo
from joint.policy import incumbent
from tests.test_peg_square import camera_view


@pytest.mark.parametrize("radius", [0.016, 0.023])
@pytest.mark.parametrize("rule", [2, 3, 4])
def test_edges_of_a_partial_opening(radius, rule):
    target = np.array([0.0097, 0.1175])
    camera = camera_view(radius, target, 0.3)
    face = np.eye(4)
    half = np.array([0.112, radius, radius])
    frame = fit.rays(camera, face, half, 50, robot.point_cloud)
    inferred = fit.infer([frame] * 2, face, half, astuple(fit.Fit(rule)))
    np.testing.assert_allclose(inferred[1:3, 3], target, atol=0.002)
    center = fit.infer([frame], face, half, astuple(fit.Fit(1)))
    assert target[1] - center[2, 3] > 0.01
    np.testing.assert_array_equal(face, np.eye(4))


@pytest.mark.parametrize("radius", [0.016, 0.020, 0.023])
@pytest.mark.parametrize("center", [(0.0097, 0.1175), (-0.0271, 0.0952), (0.031, 0.131)])
@pytest.mark.parametrize("visible", [0.18, 0.30, 0.5, 0.75, 1])
def test_three_square_fits_under_occultation(radius, center, visible):
    camera = camera_view(radius, center, visible)
    face = np.eye(4)
    half = np.array([0.112, radius, radius])
    frame = fit.rays(camera, face, half, 50, robot.point_cloud)
    for rule in (2, 3, 4):
        result = fit.infer([frame], face, half, astuple(fit.Fit(rule)))
        np.testing.assert_allclose(result[1:3, 3], center, atol=0.002)


def test_skip_without_depth_or_on_outliers():
    half = [0.11, 0.02, 0.02]
    empty = np.empty((0, 2))
    settings = astuple(fit.Fit(4))
    for sample in (empty, np.ones((8, 2)), np.arange(120).reshape(-1, 2)):
        assert fit.infer([(sample, empty)], np.eye(4), half, settings) is None


def test_wrapper_does_not_observe_another_frame_on_existing_estimate():
    target = np.eye(4)
    memory = {"target": target, "face": np.eye(4), "peg_half": [0.11, 0.02, 0.02]}
    act = fit.with_measurement(lambda x: x, memory, astuple(fit.Fit(3)), fit.WINDOWS[2], None)
    for i in range(100):
        assert act(i) == i
    assert memory["target"] is target


def test_first_successful_late_reading_stops_search_and_preserves_every_command():
    seen = []

    def sensor(step, face, half, square=False):
        seen.append((step, square))
        return 3 if step == 17 and square else None

    memory = {"target": None, "face": np.eye(4), "peg_half": [0.11, 0.02, 0.02]}
    helpers = SimpleNamespace(peg_opening=sensor)
    act = fit.with_measurement(
        lambda n: n * 2, memory, astuple(fit.Fit(0)), fit.WINDOWS[2], helpers
    )
    for i in range(1, 101):
        assert act(i) == 2 * i
        assert memory["target"] == (None if i < 17 else 3)
    assert seen == [(7, False), (7, True), (17, False), (17, True)]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rule": 5},
        {"rule": True},
        {"rule": 0, "side10": 2},
        {"rule": 1, "size10": 3},
        {"rule": 3, "window": 0, "merge": 0},
    ],
)
def test_estimator_bounds(kwargs):
    with pytest.raises(ValueError):
        fit.Fit(**kwargs)


def test_candidates_are_distinct_and_ranked_from_outcomes():
    base = incumbent()
    history = []
    programs = set()
    for slot in range(d.SLOTS):
        spec, parent = run.propose(history, d.SEED + 2)
        assert run.propose(history, d.SEED + 2) == (spec, parent)
        src = fit.compile_policy(base, spec)
        assert src.startswith(base)
        programs.add(src)
        if slot >= d.INITIAL:
            assert 0 < parent < slot
            assert sum(v != history[parent]["fit"][k] for k, v in asdict(spec).items()) == 2
        else:
            assert parent is None
        history.append(
            {
                "slot": slot,
                "parent": parent,
                "fit": asdict(spec),
                "policy": src,
                "wins": slot // 2,
                "errors": 0,
                "win_steps": slot,
            }
        )
    assert len(programs) == d.SLOTS
    assert [r["slot"] for r in run.finalists(history)] == [0, 1, 22, 23, 20, 21]
    assert d.SLOTS * d.SPLIT + d.FINALISTS * (41 - d.SPLIT) == 534


@pytest.mark.sim
def test_original_and_five_guarded_paths_in_sandbox(tmp_path):
    demo(tmp_path)
