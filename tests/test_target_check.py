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


def test_every_grid_agrees_with_collision_boxes_in_public_table_axes(monkeypatch):
    """Probe cell centers in the generated solid. Include asymmetric pieces and mirrors."""

    def intercept(boxes, material, x0, x1, y0, y1, z):
        boxes.append((x0, x1, y0, y1))

    monkeypatch.setattr(kits, "_box", intercept)
    for shape in range(len(kits.SHAPES)):
        for turn in range(4):
            monkeypatch.setattr(kits, "layout", lambda b, s=shape, t=turn: {s: (4, t)})
            center, grid = check.target(7, shape)
            np.testing.assert_array_equal(center, [-kits.TILE / 2, kits.TILE])
            boxes = []
            mask = np.rot90(kits.footprint(shape), turn)
            kits._socket(boxes, None, mask, *center)
            # Sample the simulator collision strips at every aperture cell and every
            # solid cell in the bounding rectangle. The helper treats x as axis zero.
            dimensions = mask.shape[::-1]
            indices = np.indices(dimensions).reshape(2, -1).T
            locations = center + (indices - (np.array(dimensions) - 1) / 2) * kits.CELL
            opening = np.array(
                [
                    not any(x0 < x < x1 and y0 < y < y1 for x0, x1, y0, y1 in boxes)
                    for x, y in locations
                ]
            ).reshape(dimensions)
            np.testing.assert_array_equal(grid, opening)
            measured = check.sensor.cell_centers(grid) + center
            np.testing.assert_allclose(measured, locations[opening.ravel()], atol=1e-12)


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
