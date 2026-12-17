import random

import pytest

from recovery import protocol
from recovery.subsets import check
from recovery.subsets import design as d


def test_independent_gate_matches_collected_decisions_for_every_change_mask():
    rng = random.Random(102)
    outcomes = [
        "policy_error",
        "truncated",
        "success",
        "policy_timeout",
        "invalid_action",
        "terminated",
    ]
    for full in range(16):
        for location in d.BITS.values():
            for _ in range(10):
                src = {k: rng.choices(outcomes, k=8) for k in {0, full, *d.masks(full)}}
                for k in d.masks(full):
                    if rng.random() < 0.3:
                        src[k] = src[k][: rng.randrange(8)]
                padded = {k: row + ["unavailable"] * (8 - len(row)) for k, row in src.items()}
                assert check.choose(padded, location) == d.decide(src, full, location)
    with pytest.raises(ValueError, match="lattice"):
        check.choose({0: ["truncated"] * 8, 3: ["success"] * 8}, 1)


def episode(value, policy, motion):
    return {
        "policy": policy,
        "motion": motion,
        "outcome": value,
        "observed": value not in check.GAPS,
        "success": value == "success",
        "fault": value in check.FAULTS,
        "grasped": value == "success",
        "lifted": value == "success",
    }


def test_gains_losses_and_motion_separate_incomplete_pairs():
    parent = [
        "policy_error",
        "invalid_action",
        "policy_timeout",
        "success",
        "truncated",
        "policy_error",
    ]
    revision = ["success", "policy_error", "terminated", "truncated", "truncated", "interrupted"]
    row = check.compare(
        [episode(x, "A", i) for i, x in enumerate(parent)], [episode(x, "B", 4) for x in revision]
    )
    assert (
        row["different_source"]
        == row["incomplete"]
        == row["same_outcome"]
        == row["same_motion"]
        == 1
    )
    assert row["fault_to_win"] == row["fault_to_miss"] == row["fault_to_fault"] == 1
    assert row["fault_lost"] == 2
    assert (
        row["grasped_lost"]
        == row["lifted_gained"]
        == row["success_gained"]
        == row["success_lost"]
        == 1
    )
    assert check.total([]) == {"programs": 0, "positions": 0}


def test_both_resampling_implementations_agree_and_constant_ranges_suppressed():
    rng = random.Random(106)

    def table():
        return [
            [
                episode(rng.choice(["success", "truncated", "policy_error"]), "A", "xyz")
                for j in range(8)
            ]
            for i in range(7)
        ]

    records = {k: table() for k in check.LABELS}
    records["usual_subset"] = records["usual_full"]
    lock = {"bootstrap_seed": 2026121810, "bootstrap_draws": 273}
    result = check.bootstrap(records, lock)
    assert result == check.bootstrap(records, lock, by_counts=False)
    assert result["usual"]["fault"] == {
        "subset_minus_full_pp": 0,
        "parent_95_pp": None,
        "crossed_95_pp": None,
    }
    assert result["context"]["success"]["crossed_95_pp"] is not None


def fresh_fixture():
    rng = random.Random(d.ORDER)
    scenes = list(range(64))
    lock = {"new_layouts": scenes, "comparison_positions": 39936, "order": d.ORDER}
    data = {
        "scenes": scenes,
        "layouts": scenes,
        "positions": 39936,
        "jobs": [],
        "assignments": [],
        "executions": {"episodes": 64 * 49, "native": 0, "actions": 0},
    }
    screen = {"decisions": []}
    episodes = []
    for slot in range(1, 49):
        arms = {
            a: {"selected": dict.fromkeys(d.RULES, 0), "policies": {"1": "B"}}
            for a in protocol.ARMS
        }
        if slot == 1:
            arms["context"]["selected"]["subset"] = 1
        g = {"slot": slot, "arms": arms, "parent": "A"}
        screen["decisions"].append(g)
        entries, order = d.order(g, rng)
        data["assignments"].append({"slot": slot, "entries": entries, "order": order})
        for i, policy in enumerate(order):
            name = f"policy{i:02d}"
            data["jobs"].append({"slot": slot, "policy": policy, "name": name, "reason": ""})
            for index in scenes:
                episodes.append(
                    {
                        "slot": slot,
                        "name": name,
                        "policy": policy,
                        "index": index + 1,
                        "scene": index,
                        "layout": index,
                        "reset": "d" * 64,
                        "motion": "e" * 64,
                        "steps": 0,
                        "arm_steps": 0,
                        "outcome": "policy_error" if policy == "A" else "truncated",
                        "grasped": "",
                        "lifted": "",
                    }
                )
    return episodes, screen, data, lock


def test_all_arms_use_the_identical_parent_trajectory_and_intended_denominators():
    panels = check.fresh(*fresh_fixture())
    table, result = check.describe(panels, list(range(1, 49)))
    assert len(table) == 48 * 25
    assert panels["usual_site"] == panels["parent"]
    delta = result["context_subset"]["context_full"]
    assert delta["all"]["positions"] == 3072 and delta["all"]["fault_to_miss"] == 64
    assert (
        delta["different_only"]["programs"] == 1 and delta["different_only"]["fault_decreased"] == 1
    )
    assert delta["different_only"]["same_motion"] == 64


@pytest.mark.parametrize(
    "key, replacement",
    [
        ("reset", "b" * 64),
        ("scene", 101),
        ("layout", 101),
        ("policy", "substitute"),
        ("arm_steps", 1),
        ("outcome", "bad"),
        ("index", 15),
    ],
)
def test_unmatched_episode_rejected(key, replacement):
    episodes, screen, data, lock = fresh_fixture()
    episodes[207][key] = replacement
    with pytest.raises(ValueError):
        check.fresh(episodes, screen, data, lock)
