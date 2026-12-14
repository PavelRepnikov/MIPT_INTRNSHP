"""Extreme choices follow the real later-checkpoint rule and include the actual scores."""

from itertools import product

from report import interruptions as sensitivity
from study import workflow


def test_extreme_validation_wins_cover_every_possible_selection():
    outcomes = ("success", "truncated", "interrupted")
    for a, b in product([*product(outcomes, repeat=2), ("empty", "empty")], repeat=2):
        panels = [
            {
                "checkpoint": k,
                "outcomes": list(events),
                "policy": name if "empty" not in events else "",
            }
            for k, events, name in ((5, a, "early"), (10, b, "late"))
        ]

        def options(point):
            for chosen in product(
                *[outcomes if t == "interrupted" else [t] for t in point["outcomes"]]
            ):
                yield {
                    "checkpoint": point["checkpoint"],
                    "slot": 1,
                    "policy": point["policy"] or None,
                    "trials": [{"outcome": t} for t in chosen],
                    "wins": chosen.count("success"),
                }

        brute = {workflow.choose(pair)["policy"] or "" for pair in product(*map(options, panels))}
        assert sensitivity.checkpoints(panels) == brute


def test_two_checkpoints_with_same_source_never_change_program_on_a_tie():
    p = {"checkpoint": 5, "policy": "same", "outcomes": ["success", "truncated"]}
    other = {**p, "checkpoint": 10, "outcomes": ["interrupted", "truncated"]}
    assert sensitivity.checkpoints([p, other]) == {"same"}


def test_search_losses_have_wider_bounds_than_lost_test_assignments():
    r = {
        "test": 0.1,
        "test_upper": 0.11,
        "auc": 0.5,
        "auc_upper": 0.55,
        "auc_cap": 0.75,
        "different_source_possible": False,
        "direct_search": False,
        "matched_group": True,
    }
    assert sensitivity.limits(r, "test", "test_only") == (0.1, 0.11)
    assert sensitivity.limits(r, "auc", "test_only") == (0.5, 0.5)
    assert sensitivity.limits(r, "auc", "panels") == (0.5, 0.55)
    assert sensitivity.limits(r, "test", "direct_search") == (0.1, 0.11)
    assert sensitivity.limits(r, "test", "matched_group") == (0.0, 1.0)
    assert sensitivity.limits(r, "auc", "matched_group") == (0.0, 0.75)
    changed = {**r, "different_source_possible": True}
    assert sensitivity.limits(changed, "test", "panels") == (0.0, 1.0)
    assert sensitivity.limits(changed, "auc", "panels") == (0.5, 0.55)
