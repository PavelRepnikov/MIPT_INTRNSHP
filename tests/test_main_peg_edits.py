"""Physical adoption is distinct from a decision to change one function."""

from copy import deepcopy

import pytest

from report import peg_edits as pe


def evidence():
    return {
        "outcome": "truncated",
        "diagnosis": {
            "first": "place",
            "stable": True,
            "clearance": {
                "result": "redirect",
                "alternatives": [
                    {"offset_mm": [-31, 0, 0]},
                    {"offset_mm": [-55, 0, 0], "reachable": True},
                ],
            },
        },
    }


def item(*, x=31, camera=True, gap=42.2, outcome="truncated"):
    ep = {
        "actions": [[1], [2]],
        "state_hashes": ["a", "b", "c"],
        "milestones": {"lifted": 1} if x is not None else {},
        "outcome": outcome,
    }
    measured = {
        "position": {"half_mm": 100, "x_mm": x} if x is not None else None,
        "lift_step": ep["milestones"].get("lifted"),
        "camera": camera,
        "finger": True,
        "gap_mm": gap,
        "closest_step": 2,
    }
    return ep, measured


def test_offer_uses_the_reachable_alternative_on_failed_placements():
    t = evidence()
    assert pe.offered(t) == -55
    assert pe.offered({**t, "outcome": "success"}) is None
    t["diagnosis"]["stable"] = False
    assert pe.offered(t) is None
    t["diagnosis"]["stable"] = True
    t["diagnosis"]["clearance"]["alternatives"][0]["reachable"] = True
    with pytest.raises(ValueError, match="reachable"):
        pe.offered(t)


def test_same_lift_is_a_physical_prefix_and_not_just_a_matching_scalar():
    ep, point = item()
    parent = pe.describe(ep, point)
    child = deepcopy(ep)
    child["actions"][1][0] += 1
    child["state_hashes"][2] = "d"
    same = pe.compare(parent, pe.describe(child, point))
    assert same["same_lift"] and same["shift"] == 0
    child["state_hashes"][1] = "e"
    assert not pe.compare(parent, pe.describe(child, point))["same_lift"]


def test_no_free_gains_on_early_exits_or_rejections():
    parent = pe.describe(*item())
    fault = pe.describe(*item(x=None, gap=0.1, camera=False, outcome="policy_error"))
    for child in (fault, {}):
        b = pe.compare(parent, child)
        assert all(value is None for value in b.values())
    mapped = pe.compare(parent, pe.describe(*item(x=None, gap=55, camera=False)))
    assert mapped["gap_delta_mm"] == pytest.approx(12.8)
    assert mapped["camera_removed"] and mapped["shift"] is None


def test_directions_require_matched_first_lifts():
    def row(x, y):
        a = pe.describe(*item(x=x))
        ep, measure = item(x=y, gap=21)
        ep["actions"][0] = [3]
        ep["state_hashes"][1] = "x"
        b = pe.describe(ep, measure)
        return {
            **pe.compare(a, b),
            "offered_mm": -37,
            "parent_lift_step": a["lift_step"],
            "child_lift_step": b["lift_step"],
        }

    x = pe.tally([row(10, -38), row(30, -10), row(41, None), row(None, 77)])
    assert x["matched_lifts"] == 2 and x["child_lifts"] == 3 and x["parent_lifts"] == 3
    assert x["direction"] == "white" and x["median_shift"] == pytest.approx(-0.44)
    assert x["same_lift"] == 0 and x["closer"] == 4
    assert pe.tally([row(None, 70)])["direction"] is None
    assert pe.tally([row(-41, 5)])["direction"] == "orange"
    assert pe.tally([row(0, -20)])["direction"] == "middle"
    assert pe.summary([])["direction"] == {}


def test_spurious_geometry_or_missing_measurements_are_fatal():
    with pytest.raises(ValueError, match="measurement"):
        pe.describe(*item(outcome="success", gap=0.6))
    ep, measurement = item()
    measurement["position"] = None
    with pytest.raises(ValueError, match="position"):
        pe.describe(ep, measurement)
    with pytest.raises(ValueError, match="measurement"):
        pe.describe(*item(gap=float("nan")))
