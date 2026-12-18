from types import SimpleNamespace

import pytest

from guard import planning, protocol, replay
from guard.case import design
from guard.observations import Study
from guard.scoring import GAP, WIN
from recovery.observations import Series

MISS = "truncated"
FAULT = "policy_error"


def test_repetition_scope_and_recomputed_fixed_counts():
    assert replay.schedule(design).stages == ("test",)
    assert replay.schedule(protocol).stages == ("test", "repairs", "parents")
    keys = [(design.SLOT, r) for r in design.ROLES]
    study = SimpleNamespace(design=design, order=lambda stage: keys)
    data = {
        "test": dict(
            zip(keys, [[WIN, FAULT, MISS], [MISS, WIN, GAP], [WIN, WIN, MISS]], strict=True)
        )
    }
    counts = replay.estimates(study, data)["paired_outcomes"]
    assert counts["open"] == {"paired": 2, "wins": 1, "faults": 0, "converted": 1, "lost": 1}
    assert counts["guard"] == {"paired": 3, "wins": 2, "faults": 0, "converted": 1, "lost": 0}


def test_repetition_of_candidate_gates_cannot_override_actual_deployment():
    before, after = [WIN, FAULT] + [MISS] * 6, [WIN] + [MISS] * 7
    proposals = {
        f"{r}{i}": {"policy": r if i == 1 else None, "gate": "adopt" if i == 1 else "unavailable"}
        for r in planning.RULES
        for i in range(1, 5)
    }
    row = {"slot": 47, "proposals": proposals, "choices": dict.fromkeys(planning.RULES, 1)}
    study = SimpleNamespace(data={"repairs": {"decisions": [row]}})
    repeated = {
        "parents": {(47, "parent"): before},
        "repairs": {
            (47, k): after if v["policy"] else ["unavailable"] * 8 for k, v in proposals.items()
        },
    }
    assert replay.decisions(study, repeated) == {
        "gates": {"match": 3, "unavailable": 9},
        "choices": {"match": 3},
    }
    repeated["repairs"][47, "open1"] = before
    repeated["repairs"][47, "wrapped1"] = [GAP] * 8
    assert replay.decisions(study, repeated) == {
        "gates": {"match": 1, "unverified": 1, "unavailable": 9, "changed": 1},
        "choices": {"match": 1, "unverified": 1, "changed": 1},
    }
    assert row["choices"] == {"open": 1, "wrapped": 1, "focused": 1}


def test_shared_policy_has_one_outcome_per_layout(tmp_path):
    study = Study.__new__(Study)
    entries = dict.fromkeys(planning.LABELS, "draft")
    entries["open"] = "proposal"
    group = {
        "slot": 1,
        "entries": entries,
        "programs": [
            {"name": "policy0", "policy": "proposal"},
            {"name": "policy1", "policy": "draft"},
        ],
    }
    study.groups = [group]
    study.families = {1: "source/2"}
    study._index = {
        "test": {
            (1, "policy0"): Series(
                tmp_path, tmp_path, 1, "policy0", "proposal", (4, 5), (WIN, MISS)
            ),
            (1, "policy1"): Series(tmp_path, tmp_path, 1, "policy1", "draft", (4, 5), (WIN, FAULT)),
        }
    }
    original = study.blocks()[0]["outcomes"]
    assert (
        original["parent"]
        == original["post"]
        == original["wrapped"]
        == original["focused"]
        == [WIN, FAULT]
    )
    assert original["open"] == [WIN, MISS]
    fresh = study.blocks({(1, "policy0"): [WIN, WIN], (1, "policy1"): [WIN, GAP]})[0]["outcomes"]
    assert fresh["parent"] == fresh["post"] == [WIN, GAP]
    assert fresh["open"] == [WIN, WIN]
    assert study.blocks()[0]["outcomes"] == original
    group["programs"].append({"name": "policy1", "policy": "draft"})
    with pytest.raises(ValueError, match="shared policy"):
        study.blocks()
