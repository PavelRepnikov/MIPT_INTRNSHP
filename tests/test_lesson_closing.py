"""Exact command prefixes and thresholded differences answer different questions."""

import pytest

from lessons import closing


def execution(*signals, z=40):
    return {
        "episode": {"actions": [[0] * 6 + [grip] for grip in signals]},
        "hand": [[0, 0, z - i, 45] for i in range(len(signals) + 1)],
    }


def test_changed_after_close_and_tiny_changes_at_close():
    a, b = execution(1, -1, 0), execution(1, -1, 1)
    measures = closing.compare(a, b)
    assert measures["same_through_close"] and measures["step_0"] == measures["step_v"] == 1
    assert measures["delta_z_mm"] == 0
    assert measures["first_changed_action"] == 2
    b["episode"]["actions"][1][0] = 1e-8
    assert not closing.compare(a, b)["same_through_close"]
    assert closing.compare(a, b)["first_changed_action"] == 2
    assert closing.compare(a, execution(1, 1, -1))["delta_z_mm"] == -1


def test_missing_closing_signal_is_not_agreement():
    for other in (None, execution(), execution(1, 0), execution(1, 0, 1)):
        row = closing.compare(execution(1, -1), other)
        assert row["same_through_close"] is None
        assert row["delta_z_mm"] is None and row["step_v"] is None
    row = closing.compare(execution(-1), execution(-1, 1))
    assert row["step_v"] == 0 and row["same_through_close"]
    assert row["difference"] == "length_only" and row["first_changed_action"] is None


def test_cited_versions_come_from_same_layout_and_search():
    name = "peg-lesson-04"
    rows = [
        {
            "repeat": 2,
            "task": "peg",
            "version": f"{name}.{v}",
            "stage": stage,
            "index": i,
            "seed": i,
        }
        for stage, n in (("fork", 6), ("validation", 16), ("test", 2))
        for i in range(n)
        for v in (2, 0, 1)
    ]
    cited = {(2, name)}
    panels = list(closing.panels(rows, cited))
    assert len(panels) == 22
    assert [r["version"] for r in panels[8][1]] == [f"{name}.{v}" for v in range(3)]
    with pytest.raises(ValueError, match="one record"):
        list(closing.panels(rows + rows[:1], cited))
    with pytest.raises(ValueError, match="three versions"):
        list(closing.panels(rows[1:], cited))
    rows[0]["seed"] = 33
    with pytest.raises(ValueError, match="same start"):
        list(closing.panels(rows, cited))
