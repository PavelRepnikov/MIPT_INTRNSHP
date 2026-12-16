from types import SimpleNamespace

import pytest

from wrist import census, probe, protocol


def _member(job, slot, policy, hide=None, *, status=None, leader=False, introduced=False):
    return {
        "job": job,
        "slot": slot,
        "full": policy,
        probe.MASK: hide,
        "status": status or ("probe" if hide else "absent"),
        "candidate": leader,
        "introduced": introduced,
        "arm": job,
        "rep": 1,
    }


def _jobs():
    return [SimpleNamespace(key=a, condition=a, repetition=1) for a in protocol.METHODS]


def _catalogue():
    return [
        _member("phase", 1, "a", leader=True),
        _member("phase", 4, "b", "b0", introduced=True),
        _member("wrist", 1, "a", leader=True),
        _member("wrist", 5, "c", "c0", leader=True, introduced=True),
        _member("wrist", 9, "d", status="unsupported"),
    ]


def _outcomes(scenario):
    schedules = census.difference(_catalogue(), [])
    rows = []
    for item in schedules:
        src = item["policy"]
        for i in range(6):
            state = scenario.get((src, i), "truncated")
            rows.append(
                {
                    "policy": src,
                    "scene": i,
                    "outcome": state,
                    "native": state == "success",
                    "entry": state == "success",
                    "lift": state == "success",
                    "lost": state == "interrupted",
                    "fault": state == "policy_error",
                }
            )

    def lookup(item, scene):
        hidden = item["policy"].endswith("0")
        assert scenario.get((item["policy"], scene), "") != "interrupted"
        return {
            "actions": [[0], [int(hidden)]],
            "state_hashes": ["rst", "same", "s"],
            "reset_sensor_hash": "start",
        }

    return census.programs(
        {"programs": _catalogue(), "scenes": list(range(6))}, schedules, rows, lookup
    )


def test_deduplicate_across_jobs_and_exclude_prior_even_if_interrupted():
    rows = _catalogue()
    base = census.difference(rows, [])
    assert len(base) == 6
    prior = [{"policy": s} for s in ("a", "b0")]
    rest = census.difference(rows, prior)
    assert [r["slot"] for r in rest] == [1, 2, 3, 4]
    assert {r["policy"] for r in rest} == {"b", "c", "c0", "d"}
    assert rest == census.difference(rows, prior)
    assert census.difference(rows, base) == []
    for bad in (prior * 2, [{"policy": "unknown"}]):
        with pytest.raises(ValueError, match="Prior source"):
            census.difference(rows, bad)


def test_discovery_lost_to_selection_and_empty_search():
    observed = {("b", i): "success" for i in range(5)}
    observed.update({("c", 0): "success", ("c0", 0): "policy_error"})
    rows, pairs = _outcomes(observed)
    assert len(pairs) == 12
    choices = {
        "phase": {"slot": 1, "policy": "a"},
        "wrist": {"slot": 5, "policy": "c"},
        "fresh": {"slot": None, "policy": None},
    }
    groups = census.searches(rows, _jobs(), choices)
    by_name = {r["arm"]: r for r in groups}
    b = by_name["phase"]
    assert b["first_one"] == 4 and not b["leader_one"] and b["archive_five"]
    assert b["first_useful_introduced"] and b["gap"] == 5
    assert b["archive_robust_fault"] and not b["selected_useful"]
    w = by_name["wrist"]
    assert w["selected_useful"] and w["selected_robust_loss"]
    assert not w["selected_robust_fault"] and w["gap"] == 0
    assert by_name["fresh"]["proposals"] == by_name["fresh"]["gap"] == 0
    summary = census.summarize(groups, rows, 6)
    assert summary["methods"]["fresh"]["positions"] == 6
    assert summary["pairs"]["wrist-phase"]["archive_useful"]["both"] == 1
    assert summary["pairs"]["wrist-phase"]["selected_useful"]["left_only"] == 1
    assert summary["pairs"]["wrist-phase"]["archive_five"]["right_only"] == 1
    choices["phase"] = {"slot": 4, "policy": "b"}
    with pytest.raises(ValueError, match="validation candidates"):
        census.searches(rows, _jobs(), choices)


def test_camera_discrepancy_and_losses():
    rows, changes = _outcomes({("b", 0): "success", ("b0", 0): "interrupted"})
    program = next(r for r in rows if r["full"] == "b")
    assert program["useful"] and program["hidden_lost"] == 1
    assert not program["robust_loss"] and not program["robust_fault"]
    assert changes[0]["first_change"] is None
    assert changes[1]["first_change"] == 1
    direct = next(r for r in rows if r["full"] == "a")
    assert direct["full_native"] == direct["hidden_native"] == 0
    unsupported = next(r for r in rows if r["full"] == "d")
    assert unsupported["net"] is None and unsupported["hidden_native"] is None


def test_overlapping_assignment_identifiers_and_mismatched_selection():
    rows, _ = _outcomes({})
    choices = {
        "phase": {"slot": 1, "policy": "a"},
        "wrist": {"slot": 5, "policy": "c"},
        "fresh": {"slot": None, "policy": None},
    }
    with pytest.raises(ValueError, match="Repeated proposal"):
        census.searches([*rows, rows[0]], _jobs(), choices)
    groups = census.searches(rows, _jobs(), choices)
    with pytest.raises(ValueError, match="Incomplete search"):
        census.summarize(groups[:-1], rows, 6)
