from copy import deepcopy

import pytest

from recovery import changes as c


def mock(n):
    return {
        "fault": {},
        "episode": {
            "seed": 17,
            "layout_hash": "layout",
            "reset_sensor_hash": "frame",
            "actions": [[i] * 7 for i in range(n)],
            "state_hashes": list(range(n + 1)),
        },
    }


def test_continuation_needs_nonempty_full_physical_prefix():
    parent = mock(3)
    child = mock(5)
    assert c.compare(parent, child)["continuation"]
    assert c.compare(parent, child)["suffix_arm_steps"] == 2
    idle = deepcopy(child)
    idle["episode"]["actions"][3:] = [[0] * 6 + [1]] * 2
    assert c.compare(parent, idle)["suffix_arm_steps"] == 0
    assert not c.compare(mock(0), child)["continuation"]
    assert not c.compare(parent, mock(3))["continuation"]
    changed = deepcopy(child)
    changed["episode"]["actions"][2][0] = 42
    counts = c.compare(parent, changed)
    assert counts["common_commands"] == 2 and not counts["continuation"]
    child["episode"]["state_hashes"][1] = 22
    assert not c.compare(parent, child)["continuation"]
    child["episode"]["seed"] = 89
    with pytest.raises(ValueError, match="paired start"):
        c.compare(parent, child)
    assert c.compare(parent, None)["continuation"] is None
    assert c.arm_steps([[0] * 6 + [1], [1] + [0] * 6]) == 1


def pair(i, j, before, after, gate="adopt", arm="context"):
    return {
        "pair": i,
        "slot": i * 2,
        "index": j,
        "scene": 100 + j,
        "arm": arm,
        "before": before,
        "proposed": after,
        "deployed": after if gate == "adopt" else before,
        "gate": gate,
        "changed_exception": None,
        "parent_steps": 3,
        "steps": 100,
        "arm_steps": 0,
        "continuation": 0,
        "suffix_arm_steps": None,
        "parent_near": 1,
        "parent_grasped": 3,
        "parent_lifted": None,
        "parent_entered": None,
        **dict.fromkeys(c.FLAGS),
    }


def test_clean_fault_does_not_count_as_progress():
    rows = [
        pair(1, 1, "policy_error", "truncated"),
        pair(1, 2, "success", "truncated"),
        pair(2, 1, "policy_error", "success", "lost_success"),
    ]
    stats = c.behavior(rows, "deployed")
    assert stats["transitions"]["fault"] == {"completed_failure": 1, "fault": 1}
    assert stats["fault_to_success"]["attempts"] == 0
    assert stats["fault_to_completed_failure"]["zero_arm_movement"] == 1
    assert stats["fault_to_completed_failure"]["lost_grasped"] == 1
    assert c.behavior(rows, "proposed")["fault_to_success"]["attempts"] == 1
    groups = {1: rows[:2], 2: rows[2:], 3: [pair(3, 1, "interrupted", "truncated")]}
    retained = c.retention(c.complete(groups))
    assert retained["adopted"]["net_losses"] == 1
    assert retained["adopted"]["parent_only_grasped"] == 1
    assert retained["rejected"]["net_gains"] == 1


def test_examples_prioritize_success_and_require_a_net_gain_for_rejected():
    rows = [
        pair(1, 1, "policy_error", "truncated"),
        pair(1, 2, "success", "truncated"),
        pair(2, 1, "truncated", "success", "no_reduction"),
        pair(2, 2, "success", "truncated", "no_reduction"),
        pair(3, 1, "policy_error", "success"),
        pair(3, 2, "success", "truncated"),
        pair(4, 1, "policy_timeout", "success", "no_reduction"),
    ]
    first = c.examples(rows[:2])["selected"]
    assert first[0]["index"] == 1
    selected = c.examples(rows)["selected"]
    assert [r["pair"] for r in selected] == [3, 1, 4]
    assert selected[0]["reasons"] == ["context_fault_recovery", "context_gain"]
    assert selected[1]["reasons"] == ["context_loss"]
    assert selected[2]["reasons"] == ["context_missed"]


def test_whole_panel_omission_preserves_endpoint_signs():
    rows = [
        {"panel": i, "arm": arm, "positions": 4, "deployed_wins": w, "deployed_faults": 1 - w}
        for i, arm, w in [(1, "context", 0), (1, "usual", 1), (2, "context", 1), (2, "usual", 0)]
    ]
    first, second = c.sensitivity(rows)
    assert first["success_pp"] == first["fault_reduction_pp"] == 25
    assert second["success_pp"] == second["fault_reduction_pp"] == -25
    assert c.sensitivity(rows[:2])[0]["success_pp"] is None


def test_original_insertions_are_distinct_from_vacuous_retention():
    before = ["policy_error", "success"]
    positive = c.ability(before, ["success", "success"])
    assert positive["resolved_kept_positive"] == positive["resolved_with_conversion"] == 1
    assert not positive["resolved_no_prior_win"]
    trade = c.ability(before, ["success", "truncated"])
    assert trade["any_fault_to_win"] and not trade["resolved_kept_positive"]
    assert c.ability(["policy_error"], ["truncated"])["resolved_no_prior_win"]
    assert c.ability(before, ["success", "interrupted"])["resolved_kept_positive"] is None
    assert not c.ability(["unavailable"], ["success"])["paired_complete"]
