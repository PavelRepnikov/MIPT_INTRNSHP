"""Separate verified negatives from unobserved evidence on a matched start."""

import pytest

from contrast import discrimination as disc


def example(v, **extra):
    return {
        "stage": "validation",
        "task": "peg",
        "case": 1,
        "repeat": 1,
        "unit": "u",
        "seed": 28,
        "index": 1,
        "v": v,
        "version": f"C.{v}",
        "arm": "standard",
        "turn": 1,
        "run": 1,
        "witness": 1,
        "effect": 1,
        "fault": 0,
        "H": 1,
        "lift": 1,
        "next": 0,
        "motion": "abc",
        "states": "def",
        **extra,
    }


def test_direction_depends_on_event_and_missing_is_never_negative():
    a, b, c = (
        example(0),
        example(1, effect=None),
        example(2, next=1, effect=0, motion="x", states="y"),
    )
    data = disc.derive([a, c, b, {"stage": "test"}])
    rows = data["siblings"]
    assert len(rows) == 3
    assert rows[0]["exact_commands"] and rows[0]["unequal_L"] is None
    assert rows[1]["more"] == "C.2" and rows[1]["L"] == "reverse"
    assert rows[1]["H"] == rows[1]["W"] == "both"
    assert rows[2]["L"] == "negative_gap"
    summary = next(
        r
        for r in data["discrimination"]
        if r["stage"] == "validation"
        and r["task"] == "all"
        and r["arm"] == "all"
        and r["group"] == "different_next"
        and r["sign"] == "L"
    )
    assert summary["n"] == 2 and summary["known"] == summary["gap"] == 1
    assert summary["separated"] == summary["responses"] == summary["scenes"] == 1
    assert disc.assess(None, 1) == "positive_gap"
    assert disc.assess(None, None) == "no_checks"


def test_identical_actions_can_have_different_reports():
    rows = [example(0), example(1, run=0, effect=None), example(2, fault=1)]
    data = disc.derive(rows)
    summary = next(
        r
        for r in data["discrimination"]
        if r["stage"] == "validation"
        and r["task"] == "peg"
        and r["arm"] == "standard"
        and r["sign"] == "R"
    )
    assert summary["pairs"] == 3 and summary["clean"] == summary["exact"] == 1
    assert summary["exact_unequal"] == 1 and not summary["n"]
    assert list(disc.compare([example(0)])) == []
    with pytest.raises(ValueError, match="complete triple"):
        list(disc.compare(rows[:2]))
    with pytest.raises(ValueError, match="siblings"):
        disc.contrast(example(0), example(1, seed=30))
