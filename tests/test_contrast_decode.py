"""The observation diagnostic must never learn from validation labels or sealed tests."""

from copy import deepcopy

import numpy as np
import pytest

from contrast import decode


def fake():
    row = {
        "unit": "x",
        "task": "assembly",
        "stage": "fork",
        "version": "C.1",
        "turn": "1",
        "index": "4",
        "record": "z",
        "fault": "0",
        "arm": "paired",
        "status": "matched",
        "run": "1",
        "outcome": "truncated",
        "H": "0",
        "steps": "20",
        "lift": "0",
    }
    recorded = {
        "episode": {
            "actions": [[0] * 7] * 20,
            "milestones": {"piece_2_lifted": 1},
            "outcome": "truncated",
        },
        "hand": [[5, 3, i, 80 - i] for i in range(21)],
        "notes": {"status": "matched", "events": [[0, 255, 1, 1], [9, 255, 0, 0], [10, 255, 0, 1]]},
    }
    return row, recorded


def test_features_marker_and_no_second_object_leak():
    row, recorded = fake()
    meta, x = decode.prepare(row, recorded)
    assert meta["time"] == 10 and meta["lift"] == 0 and meta["kind"] == "L+"
    assert x["base"] == [1, 0, 1, 0, 0.5, 1, 1]
    assert x["event"][7:] == [0.05, 0.75, 0, 0.10, 0.70, 0, 0.20, 0.60, 0]
    assert len(x) == 19 and all(x[m][:7] == x["base"] for m in x)
    recorded["episode"]["milestones"]["piece_1_lifted"] = 10
    record, x2 = decode.prepare({**row, "lift": "1"}, recorded)
    assert x == x2 and record["lift"] == 1


def test_no_fictitious_observations_and_match_positive_rule():
    row, item = fake()
    item["notes"]["events"].pop()
    r, x = decode.prepare(row, item)
    assert (r["kind"], r["time"]) == ("L0", 9)
    item["notes"]["events"].pop()
    r, x = decode.prepare(row, item)
    assert (r["kind"], r["time"]) == ("R", 0)
    assert x["base"][-2:] == [0, 1]
    assert all(v[7:10] == [0, 0, 0] for k, v in x.items() if k != "base")
    assert len(x["event"]) == len(decode.BASE + decode.EXTRA)


def test_select_unique_eligible_development_rows_only():
    row, item = fake()
    seen = []

    def fetch(t):
        seen.append(t)
        return item

    excluded = [
        {"stage": "test"},
        {**row, "fault": "1"},
        {**row, "arm": "anchor"},
        {**row, "status": "missing"},
        {**row, "run": "0"},
    ]
    assert len(decode.collect([*excluded, row, row], fetch)) == 1
    assert seen == [row]


def test_finite_regularized_solution_and_penalized_intercept():
    x = np.array([[1.0, -2], [1, 1], [1, 0], [1, 2]])
    for y in ([0, 0, 0, 0], [1, 1, 1, 1], [0, 1, 0, 1]):
        w = decode.fit(x, y)
        assert np.isfinite(w).all()
        residual = x.T @ (decode.predict(x, w) - y) + w
        assert np.max(abs(residual)) < 1e-8
    assert np.array_equal(decode.fit([[1], [1]], [0, 1]), [0])
    with pytest.raises(ValueError):
        decode.fit([[1], [1]], [0, 2])


def miniature():
    data = []
    units = {
        "a": {"task": "peg"},
        "b": {"task": "assembly"},
        "c": {"task": "assembly"},
        "d": {"task": "peg"},
    }
    for unit, stage, labels in [
        ("a", "fork", [1, 1, 1]),
        ("b", "fork", [0]),
        ("a", "validation", [1]),
        ("b", "validation", [0, 0, 0]),
        ("c", "validation", [1]),
    ]:
        for i, label in enumerate(labels):
            meta = {
                "unit": unit,
                "task": units[unit]["task"],
                "stage": stage,
                "lift": label,
                "record": unit + stage + str(i),
            }
            data.append(
                (meta, {"base": [1], "event": [1], **{f"control{j}": [1] for j in decode.REPEATS}})
            )
    return data, units


def test_direction_uses_other_task_only_and_averages_searches():
    data, units = miniature()
    result = decode.estimate(data, units)
    predictions = result["decode_predictions"]
    assert len(predictions) == 10
    assert all(r["event"] > 0.5 if r["source"] == "peg" else r["event"] < 0.5 for r in predictions)
    transfer = {
        r["unit"]: r
        for r in result["decode_scores"]
        if r["source"] == "peg" and r["target"] == "assembly"
    }
    assert transfer["mean"]["base"] == pytest.approx(
        (transfer["b"]["base"] + transfer["c"]["base"]) / 2
    )
    assert all(r["control_minus_event"] == 0 for r in result["decode_controls"])
    assert len(result["decode_controls"]) == 51
    empty = next(r for r in result["decode_scores"] if r["unit"] == "d")
    assert empty["n"] == 0 and empty["base"] is None


def test_target_labels_do_not_change_any_fitted_parameters():
    data, units = miniature()
    new = deepcopy(data)
    for r, _ in new:
        if r["stage"] == "validation":
            r["lift"] = 1 - r["lift"]
    a, b = (decode.estimate(g, units) for g in (data, new))
    assert a["decode_models"] == b["decode_models"]
    assert a["decode_scores"] != b["decode_scores"]
    with pytest.raises(ValueError, match="disjoint"):
        decode.estimate([*data, data[0]], units)
