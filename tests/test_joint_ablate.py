"""Pickup diagnostics use the frozen two-test choice and first-match decisions."""

from copy import deepcopy

import pytest

from evaluator import sandbox
from joint.grip import ablate, controller
from joint.grip import design as d


@pytest.fixture
def selection():
    return {
        "preferred": "fixed",
        "screen": [
            {"slot": 0, "grasp": None},
            {"slot": 5, "grasp": {"rear_mm": 58, "height10": -15, "rise_mm": 97, "ramp": 5}},
            {"slot": 7, "grasp": {"rear_mm": 34, "height10": 8, "rise_mm": 110, "ramp": 2}},
        ],
        "rules": {"double": {"default": 0, "tests": [[1, 770, 7], [0, 550, 5]]}},
    }


def test_restore_one_at_a_time_to_both_branches(selection, monkeypatch):
    prior = deepcopy(selection)
    parent = d.bases()["parent"]
    monkeypatch.setattr(ablate.run, "restore", lambda _: {"parent": parent})
    sources = ablate.programs(selection)
    assert len(set(map(sandbox.identifier, sources.values()))) == 4
    for field in controller.BOUNDS:
        roster = ablate.roster(selection, field)
        assert roster[0] is None
        for row in selection["screen"][1:]:
            assert roster[row["slot"]] == {
                **row["grasp"],
                field: getattr(controller.ORIGINAL, field),
            }
        expected = controller.edit(parent, [(1, 770, roster[7]), (0, 550, roster[5])], None)
        assert expected == sources[field]
    assert prior == selection


def test_active_uses_rule_order_even_with_one_shared_slot(selection):
    selection["rules"]["double"]["tests"][1][-1] = 7
    scores = {
        "features": [[551, 771], [551, 770], [550, 770], [0, 0]],
        "direct": {"double": {"slots": [7, 7, 0, 0]}},
    }
    panel = [107, 108, 109, 110]
    assert ablate.active(panel, selection, scores) == [
        (1, 107, "reach", 7),
        (2, 108, "volume", 7),
    ]
    scores["direct"]["double"]["slots"][1] = 0
    with pytest.raises(ValueError, match="same pickup slot"):
        ablate.active(panel, selection, scores)


def test_paired_score_includes_unchanged_settings_and_faults(selection, monkeypatch):
    cases = [(1, 107, "reach", 7), (4, 110, "volume", 5), (5, 111, "reach", 7)]
    full = ablate.subset({"policy": "program", "outcomes": "WE--E"}, [0, 3, 4])
    assert full["outcomes"] == "W-E"
    restored = ablate.subset({"policy": "restore", "outcomes": "--W"}, range(3))
    refs = [{"signature": str(s)} for _, s, *_ in cases]
    monkeypatch.setattr(ablate, "episode", lambda _, s, policy: str(s))
    row = ablate.comparison(None, cases, selection, refs, full, "rear_mm", restored)
    assert row["changed"] == 2 and row["unchanged_mismatches"] == []
    assert row["paired"]["n"] == 3
    assert row["paired"]["gains"] == row["paired"]["losses"] == 1
    assert row["branches"]["reach"]["n"] == 2
    assert row["branches"]["volume"]["delta"] == 0
    refs[1]["signature"] = "different"
    row = ablate.comparison(None, cases, selection, refs, full, "rear_mm", restored)
    assert row["unchanged_mismatches"] == [4]
    assert ablate.paired(full, restored, []) is None


def test_freeze_requires_prior_to_choice(monkeypatch, tmp_path):
    existing = tmp_path / "chosen.json"
    existing.touch()
    monkeypatch.setattr(d, "RECEIPTS", {"search": existing})
    with pytest.raises(ValueError, match="before pickup selection and test"):
        ablate.freeze()
