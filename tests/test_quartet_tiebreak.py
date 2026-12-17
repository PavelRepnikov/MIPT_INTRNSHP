"""No assessment outcomes may change a selection."""

import pytest

from quartet import tiebreak


def test_strict_validation_priority_and_empty():
    # The highest search score has lower validation. Only positions 2 and 4 tie.
    assert tiebreak.tie([0, 5, 1, 1, 1, 5, 1, 5], [8, 8, 2, 8, 2, 8, 1, 8], [0] * 4) == [
        0,
        0,
        72,
        0,
        72,
        0,
        0,
        0,
    ]
    assert tiebreak.tie([-1] * 8, [-1] * 8, [1] * 4) == [0, 36] * 4


def test_uses_the_selected_checkpoint_and_same_panel():
    keys = list("abcdefgh")
    selection = {
        "receipt": {"programs": {}},
        "groups": [
            {
                "group": 1,
                "jobs": keys,
                "scores": [0] * 8,
                "methods": {"rule": {"assignments": [[0] * 4], "deployed": [36, 0] * 4}},
            }
        ],
    }
    search, test = {}, {}
    for k in keys:
        choice = {"checkpoint": 5, "policy": k, "slot": 1}
        selection["receipt"]["programs"][k] = choice
        search[k] = {
            "curve": [
                {**choice, "wins": int(k == "e")},
                {**choice, "checkpoint": 10, "wins": 3 if k == "a" else 0},
            ]
        }
        test[k] = {"trials": [{"outcome": "success" if k == "e" else "truncated"}]}
    decisions = tiebreak.derive(selection, search)
    result = tiebreak.analyze(decisions, test)
    assert result["changed"] == result["ties"] == 1
    assert result["contrast"]["effect_pp"] == 75
    search["a"]["curve"][0]["slot"] = 4
    with pytest.raises(ValueError, match="Unexpected checkpoint"):
        tiebreak.derive(selection, search)
