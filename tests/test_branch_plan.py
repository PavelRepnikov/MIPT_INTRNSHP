"""The rule can observe founder arrivals, never subsequent success or selection."""

from copy import deepcopy

import pytest

from report import branch_plan as plan


def rows():
    programs = []
    observed = []
    for arm in plan.METHODS:
        for i in range(1, 5):
            programs.append(
                {
                    "job": arm,
                    "task": plan.design.PRIMARY[0],
                    "repetition": "3",
                    "method": arm,
                    "slot": str(i),
                    "operation": "initialize",
                    "status": "evaluated",
                    "successes": "1",
                    "policy": f"p{i}",
                    "request_sha256": f"h{i}",
                }
            )
            observed.append(
                {
                    "job": arm,
                    "slot": str(i),
                    "policy": f"p{i}",
                    "arrivals": "8" if i == 4 else "1",
                    "in_lineage": "True",
                }
            )
    return programs, observed


def test_only_individual_founders_with_two_distinct_arrivals_trigger_edits():
    assert plan.choose([0, None, 2]) == plan.choose([3, 0, 0]) == "phase"
    assert plan.choose([1, 1, 1]) == plan.choose([None] * 3) == "fresh"
    for counts in ([None, 2], [1, 2, 3, 4], [0, False, 2], [-1, 0, 0], [1, 1, 9]):
        with pytest.raises(ValueError):
            plan.choose(counts)


def test_later_trials_private_scores_and_lineage_are_irrelevant():
    programs, observed = rows()
    locked = plan.pairs(programs, observed)
    assert locked[0]["phase_view"] == "fresh"
    for p in programs:
        p["successes"] = "0"
    for o in observed:
        o["in_lineage"] = "False"
        o["lift"] = "8"
    assert plan.pairs(programs, observed) == locked
    assert plan.pairs([p for p in programs if p["slot"] != "4"], observed) == locked
    observed[1]["arrivals"] = "2"
    row = plan.pairs(programs, observed)[0]
    assert (row["phase_view"], row["fresh_view"], row["different"]) == ("phase", "fresh", 1)


def test_shared_proposals_can_have_different_status():
    programs, observed = rows()
    observed[0]["arrivals"] = observed[4]["arrivals"] = "2"
    programs[0]["status"] = "interrupted"
    with pytest.raises(ValueError, match="unavailable"):
        plan.pairs(programs, observed)
    row = plan.pairs(programs, observed[1:])[0]
    assert row["phase_1"] == "-" and row["fresh_1"] == 2
    assert (row["phase_view"], row["fresh_view"], row["different"]) == ("fresh", "phase", 1)


def test_fails_closed_on_missing_duplicate_or_changed_records():
    programs, observed = rows()
    for changed in (observed[1:], observed + [observed[1]]):
        with pytest.raises(ValueError):
            plan.pairs(programs, changed)
    for k in ("request_sha256", "policy"):
        copy = deepcopy(programs)
        copy[0][k] += "!"
        with pytest.raises(ValueError, match="same request"):
            plan.pairs(copy, observed)
