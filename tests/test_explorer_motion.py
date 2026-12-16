"""Motion measurements must refer to the displayed parent, requested edit and final retry."""

import pytest

from evaluator import simulator as sim
from report import explorer


def fixture(monkeypatch):
    edit = {
        "job": "peg",
        "slot": "2",
        "anchor": "1",
        "last_slot": "3",
        "parent_policy": "parent",
        "first_status": "invalid",
        "last_status": "evaluated",
    }
    motion = {
        **edit,
        "scene": "14",
        "offered_mm": "-71",
        "shift": "0.32",
        "parent_outcome": "truncated",
        "child_outcome": "success",
        "parent_gap_mm": "4",
        "child_gap_mm": "0",
        "parent_camera": "True",
        "child_camera": "False",
    }
    rows = {"edits": [edit], "layouts": [motion]}
    monkeypatch.setattr(explorer, "_rows", lambda folder, kind: rows[kind])
    slots = []
    for operation, status, outcome in (
        ("initialize", "evaluated", "truncated"),
        ("mutate", "invalid", "unattempted"),
        ("repair", "evaluated", "success"),
    ):
        slots.append(
            {
                "slot": str(len(slots) + 1),
                "operation": operation,
                "anchor": "1",
                "status": status,
                "policy": "parent" if not slots else "",
                "eligible": "True" if operation == "mutate" else "",
                "trials": [["14", outcome]],
            }
        )
    return {"peg": {"task": sim.PEG, "slots": slots}}, rows


def test_repair_motion_is_bound_to_the_initial_edit(monkeypatch):
    jobs, _ = fixture(monkeypatch)
    explorer._motion(jobs, None)
    a, b, c = jobs["peg"]["slots"]
    assert "motion" not in a and "motion" not in c
    assert b["motion"] == {
        "end": "3",
        "observations": [["14", "-71", "0.32", "4", "0", "True", "False"]],
    }


@pytest.mark.parametrize(
    "corrupt", ["layout", "outcome", "anchor", "retry", "duplicate", "missing"]
)
def test_unrelated_motion_is_not_attached(monkeypatch, corrupt):
    jobs, items = fixture(monkeypatch)
    if corrupt == "layout":
        items["layouts"][0]["scene"] = "42"
    if corrupt == "outcome":
        jobs["peg"]["slots"][2]["trials"][0][1] = "truncated"
    if corrupt == "anchor":
        items["edits"][0]["anchor"] = "3"
    if corrupt == "retry":
        jobs["peg"]["slots"][2]["operation"] = "mutate"
    if corrupt == "duplicate":
        items["edits"] *= 2
    if corrupt == "missing":
        items["edits"].clear()
    with pytest.raises(ValueError, match="(?i)physical replay"):
        explorer._motion(jobs, None)
