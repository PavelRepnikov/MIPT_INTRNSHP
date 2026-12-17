"""Descriptive attribution must retain shared sources and failed revisions."""

import pytest

from quartet import diagnose


def test_source_repeated_with_different_weights_and_assessment_results():
    rows = []
    for i in range(8):
        rows.append(
            {
                "policy": "repeated" if i < 2 else "unused",
                "group": "1",
                "wins": str(i + 1),
                "rule_units": 144 if i == 1 else 0,
                "matched_units": 72 if i < 2 else 0,
                "fresh_units": 144 if i == 0 else 0,
                "wrist_units": 144 if i == 1 else 0,
            }
        )
    a, b = diagnose.contributions(rows, 10, "policy")
    assert a["jobs"] == 2
    assert a["primary_pp"] == 5 and a["secondary_pp"] == 10
    assert b["primary_pp"] == 0


def test_failure_categories_disjoint_with_event_at_step_zero():
    row = {"outcome": "truncated", "grasped": "0", "lifted": "", "entered": ""}
    assert diagnose.classify(row) == "grasped"
    row["entered"] = "1"
    assert diagnose.classify(row) == "entered"
    row["outcome"] = "policy_timeout"
    assert diagnose.classify(row) == "fault"
    row["outcome"] = "success"
    assert diagnose.classify(row) == "success"


def test_repair_depth_and_lineage_are_different_from_source_inheritance():
    slots = []
    for i in range(1, 7):
        slots.append(
            {
                "job": "a",
                "arm": "wrist",
                "slot": str(i),
                "wins": "0",
                "output": "20",
                "origin": "live",
                "status": "evaluated" if i in (1, 6) else "invalid",
                "operation": "initialize" if i <= 3 else "repair",
                "parent": "" if i <= 3 else str(i - 1),
            }
        )
    run = {"arm": "wrist", "slot": "6", "job": "a", "rep": "1", "group": "1", "wins": "5"}
    assert diagnose.path(run, slots) == {3, 4, 5, 6}
    attempts = diagnose.repairs([run], {"a": slots})
    assert [r["attempt"] for r in attempts] == [1, 2, 3]
    assert [r["assessment_wins_if_selected"] for r in attempts] == [None, None, 5]
    assert all(r["alternative_available"] and r["on_selected_path"] for r in attempts)
    slots[5]["parent"] = "6"
    with pytest.raises(ValueError):
        diagnose.path(run, slots)
