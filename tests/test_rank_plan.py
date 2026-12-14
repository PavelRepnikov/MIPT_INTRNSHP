"""The fixed-archive follow-up uses no validation data in its ranking."""

from types import SimpleNamespace

import pytest

from benchmarks import splits
from evaluator import simulator as sim
from report import rank_plan
from search import logs
from study import design


def candidate(slot, wins=0, *, stable=False, carry=True, progress=900):
    return {
        "slot": slot,
        "status": "evaluated",
        "policy": str(slot),
        "successes": wins,
        "behavior": str(slot),
        "progress": progress,
        "trials": [
            {
                "feedback": {
                    "outcome": "success" if wins else "truncated",
                    "diagnosis": {
                        "reached": ["transport", "place"] if carry else [],
                        "stable": stable,
                    },
                }
            }
        ],
    }


def choose(rows, baseline):
    job = SimpleNamespace(key="job", repetition=1, rank_arrivals=False)
    return rank_plan.choices(job, rows, baseline)


def test_native_priority_and_unchanged_tie_rule_at_equal_evidence():
    winner = candidate(1, wins=1, carry=False, progress=0)
    proposed = candidate(2, stable=True)
    assert not choose([winner, proposed], winner)["changed"]
    a, b = candidate(1), candidate(2)
    assert not choose([a, b], a)["changed"]
    assert choose([a, proposed], a)["changed"]
    with pytest.raises(ValueError, match="reconstruction"):
        choose([a, proposed], proposed)


def test_empty_archive_and_ineligible_program():
    no = candidate(1, stable=True)
    no["status"] = "interrupted"
    empty = {"policy": None, "slot": None}
    assert choose([no], empty)["alternative"] == empty
    with pytest.raises(ValueError, match="no rank"):
        rank_plan.score(no)


def test_progress_uses_only_public_complete_trials():
    a = candidate(1, stable=True)
    b = candidate(2, carry=False)
    assert rank_plan.score(a) > rank_plan.score(b)
    a["trials"][0]["feedback"]["outcome"] = "policy_error"
    a["trials"][0]["private"] = {"aligned": 3}
    assert rank_plan.score(a) < rank_plan.score(b)


def test_supplementary_schedule_is_separate_and_balanced():
    from evaluator.kits import KIT_COUNT, catalog

    cfg = logs.read(rank_plan.PLAN)
    assert rank_plan.plan() == cfg
    assert cfg["max_requests"] == 0 and cfg["max_episodes"] == 5200
    for task, panels in design.main_plan()["panels"].items():
        ids = cfg["panels"][task]
        assert len(set(ids)) == len(ids) == 20
        assert min(ids) >= 0 and max(ids) < splits.DEVELOPMENT_END
        assert all(set(ids).isdisjoint(x) for x in panels.values())
    boards = catalog()
    assert [
        boards[splits.kit_for_seed(s, KIT_COUNT)]["obj_to_place"]
        for s in cfg["panels"][sim.PROCEDURAL]
    ] == list(range(20))
