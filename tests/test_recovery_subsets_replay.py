from types import SimpleNamespace

import pytest

from recovery import protocol as p
from recovery import replay as first
from recovery.subsets import design as d
from recovery.subsets import observations, replay


def test_replay_manifest_keeps_the_two_studies_separate(tmp_path):
    study = SimpleNamespace(identity={"id": d.ID, "registration": "sealed"}, receipts={})
    original = first.manifest(study)["implementation"]
    follow = first.manifest(study, replay.SCHEDULE)["implementation"]
    assert follow.items() >= original.items() and set(follow) - set(original) == set(
        replay.SCHEDULE.files
    )
    assert first.DEFAULT.stages == ("test", "repairs", "parents")
    assert replay.SCHEDULE.stages == ("test", "screen")
    with pytest.raises(ValueError, match="stages"):
        first.rerun(study, tmp_path, 4, ["parents"], schedule=replay.SCHEDULE)


def test_expand_gaps_only_on_assigned_starts():
    assert observations.expand([], True, False) == ("unavailable",) * 8
    assert (
        observations.expand(["truncated"], True, True)
        == ("truncated", "interrupted") + ("unavailable",) * 6
    )
    assert observations.expand(["interrupted"] * 64, False, True) == ("interrupted",) * 64
    with pytest.raises(ValueError, match="comparison"):
        observations.expand(["truncated"] * 63, False, True)
    with pytest.raises(ValueError, match="diagnostic"):
        observations.expand(["success"], True, False)


def test_repeated_outcomes_keep_original_decisions_even_after_a_screen_change():
    before = ["policy_error"] * 8
    after = ["truncated"] * 8
    old = d.decide({0: before, 1: after}, 1, 1)
    pair = {"site": 1, "arms": {arm: {**old, "full": 1} for arm in p.ARMS}}
    altered = {0: before, 1: before}
    data = {
        "usual": altered,
        "context": {0: before, 1: after},
        "masked": {0: before, 1: ["interrupted", *after[1:]]},
    }
    study = SimpleNamespace(
        pairs={13: pair},
        values=lambda s, a, r: data[a],
        assignments={
            13: {"entries": {"parent": "one", "usual_full": "two", "context_full": "two"}}
        },
        deployment=lambda s, label: "p" if label == "parent" else "child",
    )
    repeated = {"test": {(13, "p"): before, (13, "child"): ["success"] * 2 + after[2:]}}
    result = replay.SCHEDULE.summarize(study, repeated)
    assert result["screen_assignment_check"] == {"same": 1, "unverified": 1, "changed": 1}
    fresh = result["fresh_with_original_choices"]
    assert fresh["parent"]["faults"] == 8 and fresh["usual_full"]["insertions"] == 2
    assert fresh["usual_full"] == fresh["context_full"]
