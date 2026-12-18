from copy import deepcopy

import pytest

from guard import details, planning, trajectory
from guard.scoring import GAP, WIN

FAULT = "policy_error"
MISS = "truncated"


def test_prefix_credits_only_the_winner_among_available_rounds():
    original = [WIN, FAULT, FAULT] + [MISS] * 5
    results = [
        [MISS, WIN, WIN] + [MISS] * 5,
        [WIN] + [MISS] * 7,
        [WIN, FAULT, WIN] + [MISS] * 5,
        [],
    ]
    choices = {k: 3 for k in planning.RULES}
    proposals = {
        k + str(i): {"policy": str(i) if x else None, "outcomes": x}
        for k in planning.RULES
        for i, x in enumerate(results, 1)
    }
    decisions = [{"slot": 1, "choices": choices, "proposals": proposals}]
    calls = [
        {
            "arm": arm,
            "round": i,
            "usage": None,
            "origin": "live",
            "status": "accepted" if i < 4 else "invalid",
        }
        for i in range(1, 5)
        for arm in planning.ARMS
    ]
    result = details.curve({1: original}, decisions, calls)
    for name in planning.RULES:
        items = [r for r in result if r["rule"] == name]
        assert [r["wins"] for r in items] == [1, 1, 1, 2, 2]
        assert [r["adopted"] for r in items] == [0, 0, 1, 1, 1]
        assert [r["faults"] for r in items] == [2, 2, 0, 1, 1]
        assert [r["conversions"] for r in items] == [0, 0, 0, 1, 1]
        assert [r["positions"] for r in items] == [0, 8, 16, 24, 32]
        assert [r["episodes"] for r in items] == [0, 8, 16, 24, 24]
        assert [r["live"] for r in items] == [0, 1, 2, 3, 4]


def trial(index, outcome, move, steps=1):
    return {
        "index": index,
        "scene": index,
        "record": move + "r",
        "motion": move,
        "outcome": outcome,
        "steps": steps,
        "entered": steps if outcome == WIN else None,
        "prefix": move,
    }


def test_protected_opportunities_are_reported_separately():
    flags = {1: "both", 2: "square"}
    first = [trial(1, WIN, "A"), trial(2, MISS, "B")]
    second = [trial(1, WIN, "A"), trial(2, WIN, "C")]
    counts = details.opportunities([first, second], flags)
    assert counts == {
        "parents": 2,
        "with_win": 2,
        "any_missing": 1,
        "only_present": 1,
        "present": 2,
        "missing": 1,
    }


def test_physical_reuse_requires_equal_outcome_and_motion_and_the_same_parent_start():
    tags = {1: "both", 2: "neither", 3: "square", 4: "default", 5: "both"}
    before = [
        trial(1, WIN, "A"),
        trial(2, FAULT, "B"),
        trial(3, MISS, "C"),
        trial(4, MISS, "D"),
        trial(5, GAP, "E"),
    ]
    after = [
        trial(1, WIN, "A"),
        trial(2, FAULT, "H"),
        trial(3, WIN, "I"),
        trial(4, MISS, "J"),
        trial(5, WIN, "K"),
    ]
    values = {"parent": before, "focused": after}
    unique, links = trajectory.select([(3, values), (4, values)], tags)
    assert len(unique) == 10 and len(links) == 12
    assert {r["group"] for r in links} == {"fault", "win", "miss_with_gain"}
    assert {r["scene"] for r in links} == {1, 2, 3}
    assert links[0]["key"] == links[1]["key"] != links[6]["key"]


def test_a_longer_continuation_can_close_the_gap_without_early_progress():
    a = trial(1, FAULT, "A")
    b = {**trial(1, WIN, "B", 2), "prefix": "A"}
    selected = trajectory.select([(1, {"parent": [a], "open": [b], "guard": [b]})], {1: "square"})
    base = {
        "original": "Ar",
        "radius": 0.022,
        "half": 0.1,
        "xyz_m": [[-0.22, 0.0, 0.0]],
        "entered": None,
    }
    after = {**base, "original": "Br", "xyz_m": base["xyz_m"] + [[0, 0, 0]], "entered": 2}
    packets = {"0001-0001-0": base, "0001-0001-1": after}
    rows, summary = trajectory.derive(selected, packets)
    assert summary["recordings"] == 2 and summary["commands"] == 3 and summary["rows"] == 3
    assert rows[-1]["common_change_mm"] == 0 and rows[-1]["full_change_mm"] == -205
    assert summary["by_group"]["cleared_continued"]["guard"]["full"]["closer"] == 1
    assert summary["by_group"]["fault_missing"]["guard"]["wins"] == 1
    changed = deepcopy(packets)
    changed["0001-0001-1"]["xyz_m"] = [[-0.19, 0.0, 0.0], [0, 0, 0]]
    with pytest.raises(ValueError, match="prefix coordinates"):
        trajectory.derive(selected, changed)


def test_absent_commands_cannot_be_credited_with_geometric_progress():
    selected = trajectory.select([(1, {"parent": [trial(1, FAULT, "A", 0)]})], {1: "neither"})
    rows, summary = trajectory.derive(
        selected,
        {
            "0001-0001-0": {
                "original": "Ar",
                "xyz_m": [],
                "radius": 0.022,
                "half": 0.1,
                "entered": None,
            }
        },
    )
    assert rows[0]["nearest_mm"] is None
    assert rows[0]["full_change_mm"] is None
    assert summary["by_group"]["fault"]["parent"]["no_commands"] == 1
