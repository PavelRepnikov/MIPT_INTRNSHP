"""Retain failures and select the first shared miss in each observed category."""

import pytest

from joint import check, movies
from joint.pace import publish


def test_still_unsolved_and_contact_are_counted_only_on_misses():
    table = [
        {
            "learned": value,
            "learned_category": kind,
            "learned_peg_last5": grip,
            "learned_camera_last5": 0,
            "activated": 1,
            "programs_succeeded": n,
            "learned_recovery": 0,
        }
        for value, kind, n, grip in (
            ("W", "success", 2, 1),
            ("-", "missing", 0, 0),
            ("-", "short", 0, 1),
            ("-", "short", 1, 0),
        )
    ]
    match = publish.residual(table)
    assert match["misses"] == match["activated"] == 3
    assert match["all_failed"] == match["groups"]["short"] == 2
    assert match["groups"]["missing"] == match["learned_peg_last5"] == 1
    assert match["learned_camera_last5"] == match["recovery"] == 0
    observations = {"rows": [{"seed": i, "target": i != 1} for i in range(4)]}
    policies = {"learned": {"outcomes": "W---"}, "other": {"outcomes": "W--W"}}
    diagnostics = {
        i: ({"lifted"} if i == 1 else {"entered"}, False, [False, i == 2]) for i in range(4)
    }
    check.check_residual(observations, observations, policies, diagnostics, match)
    diagnostics[2][2][0] = True
    with pytest.raises(ValueError, match="remaining timing failures"):
        check.check_residual(observations, observations, policies, diagnostics, match)


def test_shared_misses_are_matched_and_kept_in_order():
    seeds = [84, 37, 161, 41, 5]
    modes = ["short", "no_grasp", "success", "short", "no_grasp"]
    data = {"policies": {"learned": {"outcomes": "--W--"}, "parent": {"outcomes": "W-W--"}}}
    rows = [
        {
            "seed": str(seed),
            "layout": str(i + 1),
            "learned_category": modes[i],
            **{k: v["outcomes"][i] for k, v in data["policies"].items()},
        }
        for i, seed in enumerate(seeds)
    ]
    cases = list(movies.remaining_misses(data, seeds, rows))
    assert [(tag, i, a, b) for tag, _, i, a, b in cases] == [
        ("pace-drive-miss-no_grasp", 1, "pace_parent", "pace_learned"),
        ("pace-drive-miss-short", 3, "pace_parent", "pace_learned"),
    ]
    rows[2]["seed"] = "303"
    with pytest.raises(ValueError, match="independent failure example"):
        list(movies.remaining_misses(data, seeds, rows))
