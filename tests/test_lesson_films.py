"""Verify example sampling separately from the simulator and clocks."""

import pytest

from lessons import films


def row(j, family, v=0, i=0, success=False, difference="", **kw):
    return {
        "stage": "fork",
        "task": "peg",
        "repeat": 1,
        "index": i,
        "seed": i + 1,
        "arm": family.split("-")[1],
        "version": f"{family}.{v}",
        "outcome": "success" if success else "truncated",
        "record": str(j),
        "policy": "source",
        "steps": 5,
        "v1_difference": difference,
        **kw,
    }


def test_movies_show_first_in_call_order_and_both_signs():
    a, b = "peg-report-04", "peg-lesson-04"
    items = [
        row(1, a, success=True),
        row(2, a, 1, difference="same"),
        row(3, b),
        row(4, b, 1, success=True, difference="changed"),
        row(5, b, 1, i=1),
        row(6, a, stage="test"),
        row(7, b, stage="test"),
        row(8, a, i=1, stage="test"),
        row(9, b, i=1, success=True, stage="test"),
        row(10, a, i=2, success=True, stage="test"),
        row(11, b, i=2, stage="test"),
        row(12, a, i=3, success=True, stage="test"),
        row(13, b, i=3, stage="test"),
    ]
    calls = [{"repeat": "1", "name": name, "slot": n} for n, name in enumerate((b, a), 1)]
    pairs = [{"repeat": "1", "id": name, "status": "paired"} for name in (a, b)]
    groups = films.choose(items, calls, pairs)
    assert {g["kind"]: [int(r["record"]) for r in g["clips"]] for g in groups} == {
        "training": [4, 5],
        "switch_changed": [3, 4],
        "switch_same": [1, 2],
        "lesson_win": [8, 9],
        "report_win": [10, 11],
    }
    assert len(films.clips(groups)) == 9


def test_identical_test_selection_only_needs_one_recording():
    cases = [row(1, "peg-report-04", stage="test"), row(1, "peg-lesson-04", stage="test")]
    groups = films.choose(cases, [], [])
    assert groups[0]["kind"] == "neither"
    assert len(films.clips(groups)) == 1


def test_film_action_indices_are_before_the_state_transition():
    case = row(1, "peg-report-04", steps=2)
    result = {
        "episode": {
            "milestones": {"lifted": 2},
            "actions": [[0] * 6 + [1], [0.2] + [0] * 5 + [-1]],
        },
        "hand": [[20, 12, 4, 80], [25, 12, 4, 80], [32, 12, 5, 65]],
        "success": False,
        "simulator": {"control_hz": 20},
    }
    film = films.view(result, case)
    assert len(film["actions"]) + 1 == len(film["hand"])
    assert film["hand"][1][-1] == 80 and film["actions"][1][-1] == -1
    assert film["still"] == 2 and film["hand"][2][-1] == 65
    result["episode"]["actions"].append([0] * 7)
    with pytest.raises(ValueError, match="one bounded action"):
        films.view(result, case)
