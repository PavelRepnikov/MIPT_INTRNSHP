"""A larger archive should earn no assessment-guided retries."""

from fractions import Fraction
from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from wrist import screening as screen


def group(n, early=1):
    return {
        "priority": [{"slot": i, "policy": f"p{i}"} for i in range(1, n + 1)],
        "checkpoints": [early, 1 if n else None],
        "job": "a",
        "repetition": 1,
        "method": "phase",
    }


def panel(n, width, value="truncated"):
    return {f"p{i}": [value] * width for i in range(1, n + 1)}


@pytest.mark.parametrize("size", range(11))
def test_screening_uses_only_the_intended_budget_and_honours_ties(size):
    g = group(size, 1 if size else None)
    if size >= 2:
        g["checkpoints"][0] = 2
    inputs = {i: [0] * 20 for i in range(1, size + 1)}
    picks, weights = screen.choose(g, inputs)
    best = 1 if size else None
    assert [r[:2] for r in picks.values()] == [(best, 40), (best, 40), (best, 20 * size)]
    assert sum(weights.values()) == weights[best] == 1
    if size >= 2:
        visits = picks["race"][2]
        assert sum(r["end"] - r["start"] for r in visits) == 40
        assert all(r["end"] == 4 for r in visits[:size])


def test_assessment_swap_changes_rates_but_never_allocations():
    selection = panel(3, 20)
    selection["p3"][:4] = ["success"] * 4
    evaluation = panel(3, 12)
    evaluation["p3"] = ["success"] * 11 + ["interrupted"]
    evaluation["p1"] = ["interrupted"] + ["truncated"] * 11
    two, race, all_slots = list(screen.compare(group(3), selection, evaluation))
    assert race["slot"] == all_slots["slot"] == 3 and two["slot"] == 1
    assert (race["gains"], race["losses"], race["low"], race["high"]) == (11, 0, 10, 12)
    assert two["low"] == two["high"] == 0
    evaluation["p1"], evaluation["p3"] = evaluation["p3"], evaluation["p1"]
    swapped = list(screen.compare(group(3), selection, evaluation))[1]
    assert swapped["slot"] == 3 and swapped["net"] == -11
    for key in ("order_weights", "cost", "allocations"):
        assert swapped[key] == race[key]


def test_exact_order_response_to_one_win_in_ten_way_screen():
    values = {i: [0] * 20 for i in range(1, 11)}
    values[10][0] = 1
    picks, weights = screen.choose(group(10), values)
    assert picks["two"][0] == 1 and picks["race"][0] == 10
    assert weights[10] == Fraction(1, 5) and weights[1] == Fraction(4, 5)
    with pytest.raises(ValueError, match="screening width"):
        screen.choose(group(10), {**values, 1: [1] * 32})


def test_empty_early_leader_and_repeated_behavior_keep_all_proposals():
    job = SimpleNamespace(slots=10, task=sim.PEG, key="a", condition="fresh", repetition=1)
    rows = [
        {
            "slot": i,
            "policy": f"p{i}",
            "status": "invalid" if i <= 5 else "evaluated",
            "trials": [],
            "successes": int(i == 9),
            "progress": 0,
            "behavior": i % 2,
        }
        for i in range(1, 11)
    ]
    info = screen.priority(job, rows)
    assert info["checkpoints"] == [None, 9]
    assert [r["slot"] for r in info["priority"]] == [9, 6, 7, 8, 10]
    outcomes = list(screen.compare(info, panel(10, 20), panel(10, 12)))
    assert all(r["slot"] == 9 for r in outcomes)
    rows[3]["status"] = "evaluated"
    info = screen.priority(job, rows)
    assert info["checkpoints"] == [4, 9]
    assert [r["slot"] for r in info["priority"]] == [9, 4, 6, 7, 8, 10]
