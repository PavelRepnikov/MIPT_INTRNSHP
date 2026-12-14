"""Optimistic ceilings keep unswitched pairs and use the registered denominator."""

import pytest

from evaluator import simulator as sim
from report import bottlenecks


def test_maximum_contribution_and_maximum_total_are_distinct():
    base = {
        "assigned": 100,
        "left": 10,
        "right": 19,
        "reason": "permission",
        "same_selection": False,
        "permission_first": True,
        "redirected": True,
    }
    other = {
        **base,
        "redirected": False,
        "permission_first": False,
        "reason": "execution",
        "left": 9,
        "right": 0,
    }
    out = bottlenecks.headroom([base, other])
    assert out["effect_pp"] == 0
    assert out["redirected"]["observed_contribution_pp"] == -4.5
    assert out["redirected"]["upper_contribution_pp"] == 40.5
    assert out["redirected"]["upper_total_pp"] == 45
    assert bottlenecks.headroom([other])["redirected"]["upper_total_pp"] == 9
    with pytest.raises(ValueError, match="panel"):
        bottlenecks.headroom([base, {**other, "assigned": 10}])


def test_different_programs_cannot_pool_their_grasps_or_successes():
    job = {
        "job": "key",
        "task": sim.PEG,
        "method": "phase",
        "eligible": "0",
        "redirects": "0",
        "wins": "2",
        "assigned": "100",
    }
    lineage = {
        "founder_wins": "0",
        "final_search_wins": "1",
        "chosen_search_wins": "1",
        "chosen_validation_wins": "0",
        "origin": "mutate",
        "has_mutation": "True",
    }
    trials = []
    for slot in range(1, 6):
        for scene in (1, 2):
            trials.append(
                {
                    "slot": str(slot),
                    "scene": str(scene),
                    "status": "evaluated" if slot != 3 else "interrupted",
                    "arrival": "False",
                    "entry": "",
                    "lift": "",
                    "grasp": "4" if scene == slot % 2 + 1 else "",
                    "outcome": "success" if slot > 3 and scene == slot % 2 + 1 else "truncated",
                }
            )
    stages = [{"slot": str(k), "eligible": "False", "flag": "False"} for k in (1, 2, 4, 5)]
    item = bottlenecks.profile(job, trials, stages, lineage)
    assert item["programs"] == 4 and item["panel"] == 2
    assert item["max_grasp"] == item["max_native"] == 1
    assert item["first_positive_slot"] == 4
    stats = bottlenecks.coverage([item])
    assert stats["first_win_after_founders"] == 1
    assert stats["wins_without_validation_success"] == 2 and stats["wins_without_both"] == 0
    with pytest.raises(ValueError, match="Incomplete"):
        bottlenecks.profile(job, trials[1:], stages, lineage)
    with pytest.raises(ValueError, match="Repeated"):
        bottlenecks.profile(job, trials + trials[-1:], stages, lineage)
