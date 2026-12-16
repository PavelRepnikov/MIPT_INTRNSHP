"""A change in a command is visible one frame later. Private data stay in the replay."""

import math

import pytest

from wrist import geometry


def test_distance_splits_axial_and_transverse_with_square_bounds():
    assert geometry.coordinates((-15, 5, -5), 5)[:3] == (0, 0, 0)
    gap, depth, transverse, axis = geometry.coordinates((-18, 5, -9), 5)
    assert (gap, depth, transverse) == (5, 3, 4)
    assert axis == math.hypot(5, 9)


def trajectory(points):
    return {"trace": "t", "scene": 5, "tip": points, "radius": 4}


def test_start_is_excluded_and_first_minimum_is_preserved():
    trace = trajectory([[1, 0, 0], [-16, 5, 1], [-19, 0, 0], [-16, 5, 1]])
    episode = {"trace": "t", "scene": 5, "outcome": "truncated", "steps": 3}
    row = geometry.describe(episode, trace)
    assert (
        row["closest"] == 1
        and row["reason"] == "tie"
        and row["gap_mm"] == pytest.approx(math.sqrt(2))
    )
    with pytest.raises(ValueError, match="successful tip"):
        geometry.describe({**episode, "outcome": "success"}, trace)
    with pytest.raises(ValueError, match="geometry"):
        geometry.describe({**episode, "steps": 2}, trace)
    assert geometry.describe({**episode, "steps": 0}, trajectory([[0, 0, 0]]))["gap_mm"] is None


def test_fixed_horizon_uses_same_state_index_for_both_policies():
    before = [[-40, 4, 3]] * 7
    a = trajectory(before + [[-13, 0, 0], [-13, 5, 7]])
    b = trajectory(before + [[-20, 6, 8]])
    assert geometry.pair(a, b, 2) == (round(-math.sqrt(45), 6), -10)
    assert geometry.pair(a, b, 3) == (None, None)
    assert geometry.pair(a, a, None) == (None, None)
    with pytest.raises(ValueError, match="positions"):
        geometry.pair(a, b, None)
    with pytest.raises(ValueError, match="positions"):
        geometry.pair(a, b, 7)
