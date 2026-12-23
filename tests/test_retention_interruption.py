"""Explore the missing outcome classes without overwriting any registered input."""

import copy

import pytest

from retention import interruption


def sample():
    rows = {}
    panel = {}
    for n, arm, turn in [
        ("A", "recent", 0),
        ("B", "hold", -1),
        ("C", "recent", 1),
        ("D", "hold", 1),
        ("E", "recent", 2),
        ("F", "hold", 2),
    ]:
        key = n + ".0"
        v = {
            "name": key,
            "v": 0,
            "train": [{"result": "truncated"}] * 6,
            "signals": [{"hold": 1 if n == "B" else None}] * 6,
        }
        rows[n] = {"arm": "anchor" if turn <= 0 else arm, "turn": turn, "versions": [v]}
        if turn <= 0:
            rows[n]["archive"] = arm
        panel[key] = [{"result": "truncated"}] * 16
    cells = [("B.0", 3), ("D.0", 2), ("C.0", 5), ("F.0", 3)]
    for key, i in cells:
        panel[key][i] = {"result": "interrupted"}
    return rows, panel, cells


def test_changed_fallback_and_new_pick_are_distinct():
    rows, panel, cells = sample()
    copy_before = copy.deepcopy(panel)
    observed = ["truncated", "truncated", "success", "truncated"]
    summary, cases = interruption.sensitivity(rows, panel, cells, observed)
    assert len(cases) == summary["combinations"] == 81
    assert summary["original"]["new"] == {"recent": "E.0", "hold": "F.0"}
    assert summary["original"]["protected"] == {"recent": "E.0", "hold": "B.0"}
    assert summary["rerun"]["new"] == {"recent": "C.0", "hold": "F.0"}
    assert summary["rerun"]["protected"] == {"recent": "C.0", "hold": "B.0"}
    assert summary["changes"]["new_recent"] == 27
    assert not any(v for k, v in cases[0].items() if k.startswith("change_"))
    assert panel == copy_before


def test_reject_replacing_an_observed_failure():
    rows, panel, _ = sample()
    with pytest.raises(ValueError, match="only unobserved episodes"):
        interruption.apply(rows, panel, [("B.0", 1)], ["success"])
