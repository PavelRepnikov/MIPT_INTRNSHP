"""Fixture choices for videos are fixed even if later outcomes look better."""

from types import SimpleNamespace

import pytest

from study import design
from wrist import movies, probe, protocol


def test_examples_use_registered_order_and_keep_faults_in_the_main_comparison():
    plan = protocol.schedule(demo=True)
    jobs = list(design.jobs(plan))
    test = {}
    scenes = [90, 8, 41]
    for j in jobs:
        outcomes = {
            "phase": ["interrupted", "policy_error", "success"],
            "wrist": ["truncated", "success", "policy_timeout"],
            "fresh": ["empty", "empty", "empty"],
        }
        test[j.key] = {
            "slot": 3,
            "policy": j.condition,
            "trials": [
                {"scene": n, "outcome": v}
                for n, v in zip(scenes, outcomes[j.condition], strict=True)
            ],
        }
    selected = movies.examples(plan, test, {"scenes": [], "programs": []}, [])
    assert selected["phase-failure"]["phase"]["scene"] == 8
    assert selected["wrist-failure"]["wrist"]["scene"] == 90
    assert selected["wrist-only"]["phase"]["outcome"] == "policy_error"
    assert selected["phase-only"]["wrist"]["scene"] == 41
    assert selected["fresh-failure"] is selected["fresh-success"] is None
    for job in jobs:
        test[job.key]["policy"] = "identical"
    selected = movies.examples(plan, test, {"scenes": [], "programs": []}, [])
    assert selected["wrist-only"] is selected["phase-only"] is None


def test_geometric_example_requires_a_real_command_change_and_no_fault():
    plan = protocol.schedule(demo=True)
    jobs = list(design.jobs(plan))
    test = {j.key: {"trials": []} for j in jobs}
    removal = {
        "programs": [{"job": j.key, "full": "y", probe.MASK: "x", "slot": 3} for j in jobs],
        "scenes": [9, 8, 7, 6, 5],
    }
    default = {"full": "success", "hidden": "truncated", "first_change": 0}
    cases = [
        {**default, "scene": 5, "job": jobs[1].key},
        {**default, "scene": 9, "job": jobs[0].key, "hidden": "invalid_action"},
        {**default, "scene": 8, "job": jobs[0].key, "first_change": None},
        {**default, "scene": 6, "job": jobs[0].key, "full": "truncated", "hidden": "success"},
        {**default, "scene": 7, "job": jobs[0].key},
    ]
    chosen = movies.examples(plan, test, removal, cases)
    assert chosen["hidden-only"]["hidden"]["scene"] == 6
    assert chosen["full-only"]["full"]["scene"] == 7


def test_prefix_counts_only_commands_issued_in_both_runs():
    a = SimpleNamespace(actions=[[1], [2]], reset_sensor_hash="same", state_hashes=[1, 2, 3])
    b = SimpleNamespace(actions=[[1]], reset_sensor_hash="same", state_hashes=[1, 2])
    assert movies.comparison([a, b]) == {"common_commands": 1, "change": None}
    b.actions.append([3])
    b.state_hashes.append(4)
    assert movies.comparison([a, b]) == {"common_commands": 1, "change": 1}
    b.state_hashes[1] = 5
    with pytest.raises(ValueError, match="physical"):
        movies.comparison([a, b])
