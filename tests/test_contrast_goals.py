"""Time and boundary checks for the diagnostic layer of the reader."""

import pytest

from contrast import goals


def test_native_boundaries_and_same_frame():
    assert goals.mask("peg", [0.0, -0.02, 0.0]) == 7
    assert goals.mask("peg", [-0.01, 0.00001, 0.0]) == 5
    assert goals.mask("assembly", [0.0, 0.0, 0.0, True, True]) == 24
    assert goals.mask("assembly", [-0.01, -0.01, -0.01, True, False]) == 15
    with pytest.raises(ValueError):
        goals.mask("assembly", [-0.01, -0.01, -0.01, 1, 1])

    row = {"steps": "3", "task": "peg", "success": "0"}
    values = [[0.5, -1.0, 0.0], [0.2, 0.0, 0.0], [-1.0, 1.0, 0.0]]
    assert goals.observe(row, {"values": values}) == ([[1, 6], [3, 5]], [])
    with pytest.raises(ValueError, match="native end"):
        goals.observe({**row, "success": "1"}, {"values": values})
    with pytest.raises(ValueError, match="native end"):
        goals.observe(row, {"values": [values[0], [0.0, 0.0, 0.0], values[2]]})


def test_observation_precedes_next_command():
    row = {"steps": "3", "task": "peg", "success": "1"}
    trace = {"status": "matched", "changes": [[0, "4"], [1, hex(4 | (1 << 108))[2:]], [2, "2"]]}
    data = {"values": [[1.0, 0.0, 1.0], [2.0, -1.0, 1.0], [0.0, -1.0, 0.0]], "reach": trace}
    assert goals.observe(row, data) == ([[1, 2], [3, 7]], [[0, "4"], [2, "2"]])
    assert not goals.observe(row, {**data, "reach": {"status": "diverged"}})[1]
    actions = [[0] * 6 + [v] for v in (1, 0.2, 0, -0.2, -1)]
    series = goals.controls({"episode": {"actions": actions}})
    assert series == [[0, 1], [2, 0], [3, -1]]
    rows = [{"record": "j", "steps": "5", "distinct": "1", "outcome": "truncated"}]
    goals.check_commands(rows, {"j": series})
    for invalid in [
        series[1:],
        series + [[5, 1]],
        series + [[4, -1]],
        [[0, True]],
        [[0, 0], [0, 1]],
    ]:
        with pytest.raises(ValueError):
            goals.check_commands(rows, {"j": invalid})


def test_empty_episode_does_not_invent_release():
    row = {
        "record": "a",
        "steps": "0",
        "distinct": "1",
        "outcome": "policy_error",
        "task": "peg",
        "success": "0",
    }
    assert goals.observe(row, {"values": []}) == ([], [])
    goals.check_commands([row], {"a": []})
    with pytest.raises(ValueError):
        goals.check_commands([row], {"a": [[0, -1]]})


def test_first_lift_is_distinct_from_cap():
    assert goals.lifts("assembly", bytes([1, 4, 36, 64, 68, 0])) == [
        [1, 0],
        [2, 1],
        [4, 2],
        [5, 3],
        [6, 0],
    ]
    assert goals.lifts("peg", bytes([3, 5, 4, 8])) == [[1, 0], [2, 1], [4, 0]]
