from dataclasses import replace

import numpy as np
import pytest

from evaluator import kits, protocol
from evaluator.policy import Observation
from report import target_check as check


def test_reasons_separate_visible_candidate_from_selection():
    xy = np.zeros(2)
    truth = np.array([[0, 1], [1, 1]], dtype=bool)
    correct = (xy, truth)
    wrong = (xy, ~truth)
    for count, holes, kind in (
        (19, [correct], "few_points"),
        (20, [], "no_opening"),
        (21, [wrong], "wrong_grid"),
        (22, [correct], "rejected"),
    ):
        row = check.classify(count, holes, None, xy, truth)
        assert row["reason"] == kind and row["missing"] and not row["within_clearance"]
    for gap, mask, reason, fine in (
        (0.001, truth, "correct", True),
        (0.0015, truth, "correct", False),
        (0.020, truth, "wrong_center", False),
        (0.002, ~truth, "wrong_mask", False),
    ):
        pose = np.eye(4)
        pose[0, 3] = gap
        fit = {"target": pose, "grid": mask}
        row = check.classify(20, [(np.array([gap, 0]), mask)], fit, xy, truth)
        assert row["reason"] == reason and row["within_clearance"] == fine and not row["missing"]
        with pytest.raises(ValueError, match="measured"):
            check.classify(20, [], fit, xy, truth)


def test_quarter_turn_sets_table_axes(monkeypatch):
    monkeypatch.setattr(kits, "layout", lambda b: {0: (4, 1)})
    xy, grid = check.target(7, 0)
    np.testing.assert_array_equal(xy, np.array([-0.5, 1.0]) * kits.TILE)
    np.testing.assert_array_equal(grid, np.rot90(kits.footprint(0)))


def test_missing_and_spoiled_counts_are_paired_on_reset_not_summed_across_views():
    rows = []
    for i, classes in enumerate(
        (("rejected", "correct", "few_points"), ("correct", "wrong_center", "correct"))
    ):
        for view, reason in zip(check.VIEWS, classes, strict=True):
            rows.append(
                {
                    "scene": i,
                    "view": view,
                    "reason": reason,
                    "within_clearance": False,
                    "missing": reason in ("rejected", "few_points"),
                }
            )
    both, base, hand = check.summarize(rows, [1, 0])
    assert both["missing"] == 1 and both["correct"] == 1
    assert base["recovered_missing"] == base["spoiled_correct"] == 1
    assert hand["recovered_missing"] == hand["spoiled_correct"] == 0
    with pytest.raises(ValueError, match="views"):
        check.summarize(rows + rows[:1], [1, 0])


def test_a_view_ablation_never_mutates_the_original_observation(monkeypatch):
    obs = Observation(np.zeros(9), np.zeros(9), dict.fromkeys(protocol.CAMERAS))
    copy = replace(obs, cameras=dict(obs.cameras))
    seen = []

    def landmarks(frame, kind):
        assert kind == "piece"
        seen.append(tuple(frame.cameras))

    monkeypatch.setattr(check.sensor, "_holes", lambda frame: ([], []))
    monkeypatch.setattr(check.vision, "landmarks", landmarks)
    assert len(list(check.estimates(obs))) == 3
    assert obs.cameras == copy.cameras
    assert seen == [protocol.CAMERAS, *[(key,) for key in protocol.CAMERAS]]
