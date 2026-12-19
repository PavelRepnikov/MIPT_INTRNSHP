"""Checks for the human-facing summaries without replaying a simulator."""

import copy
from pathlib import Path

import pytest

from joint import diagnose, movies, summary, view
from joint.policy import START
from joint.route import publish


def attempt(actions):
    return {
        "episode": {
            "actions": actions,
            "seed": 5,
            "layout_hash": "scene",
            "reset_sensor_hash": "frame",
            "state_hashes": ["s" + str(i) for i in range(len(actions) + 1)],
            "outcome": "truncated",
            "milestones": {"grasped": 1, "lifted": 2},
        },
        "radius": 0.019,
        "tip": [[-0.115, 0, 0]] * len(actions),
        "contact": [[1.1, 1.0]] * len(actions),
        "end": None,
    }


def test_first_difference_counts_commands_from_one():
    a = attempt([0, 1, 1, 1, 2])
    b = attempt([0, 1, 1, 1, 3])
    assert diagnose.divergence(a, a) == (None, True)
    assert diagnose.divergence(a, b) == (5, True)
    assert diagnose.divergence(a, attempt([0, 1, 1])) == (4, True)
    b["episode"]["state_hashes"][4] = "different"
    assert diagnose.divergence(a, b) == (5, False)
    b["episode"]["reset_sensor_hash"] = "different"
    with pytest.raises(ValueError):
        diagnose.divergence(a, b)


def test_diagnostics_keep_entry_distinct_from_completion():
    r = attempt([0, 1, 1, 1, 2])
    info = diagnose.row(r, r, "initial", 1, "selected")
    assert info["best_gap_mm"] == 100 and info["category"] == "no_entry"
    assert (info["camera_last5"], info["peg_last5"]) == (1, 0)
    assert diagnose.row(attempt([0, 1]), r, "missing", 1, "x")["camera_last5"] == 0
    ep = r["episode"]
    ep["milestones"]["entered"] = 5
    assert diagnose.category(ep) == "short"
    ep["outcome"] = "success"
    assert diagnose.category(ep) == "success"
    ep["outcome"] = "policy_timeout"
    assert diagnose.category(ep) == "fault"


def test_recovery_switch_and_measurement_clock():
    r = attempt([0, 1, 1, 1, 2])
    r["end"] = 3
    rows = [diagnose.row(r, r, "initial", 1, k) for k in summary.LABEL]
    next(row for row in rows if row["name"] == "no_rescue")["first_difference_from_selected"] = 4
    info = diagnose.summarize(rows, {"carry": 15, "settle": 20, "ramp": 12, "looks": 2, "lead": 7})
    assert info["recovery_check"] == {"on_time": 1}
    assert info["expected_fit_commands"] == [74, 79]
    assert info["expected_ramp_start"] == 83 and info["expected_full_target"] == 94


def test_select_examples_in_panel_order_with_both_signs():
    data = {
        "policies": {k: {"outcomes": "W-W-"} for k in summary.LABEL},
        "groups": {"7/staged": {"outcomes": "W-"}, "7/joint": {"outcomes": "-W"}},
    }
    data["policies"]["incumbent"]["outcomes"] = "-WW-"
    groups = {"groups": [{"seed": 7}]}
    examples = {tag: i for tag, _, i, _, _ in movies.examples(groups, data)}
    assert examples == {"gain": 0, "loss": 1, "agree": 2, "miss": 3, "together": 1, "staged": 0}


def test_histories_retain_all_positions_and_ties():
    entry = {
        "slot": 0,
        "origin": "initial",
        "policy": "a",
        "starts": 16,
        "wins": 5,
        "win_steps": 412,
        "recipe": vars(START),
        "errors": 0,
        "parent": None,
        "changed": [],
    }
    entries = [
        entry,
        {**entry, "slot": 1, "parent": 0, "policy": "b"},
        {**entry, "slot": 2, "parent": 1, "wins": 6, "policy": "c"},
    ]
    original = copy.deepcopy(entries)
    traces = list(summary.trials("screen", entries, {0, 2}))
    assert [r["leader_slot"] for r in traces] == [0, 0, 2]
    assert [r["advanced"] for r in traces] == [1, 0, 1]
    assert entries == original
    assert summary.ancestry(entries, 2) == [0, 1, 2]
    entries[1]["parent"] = 1
    with pytest.raises(ValueError):
        summary.ancestry(entries, 2)


def test_viewer_safely_embeds_model_text():
    html = view.render({"idea": "</script><script>window.pwned=1</script>&\u2028"})
    assert b"</script><script>window.pwned" not in html
    assert rb"\u003c/script\u003e" in html
    assert b"__JOINT_STUDY__" not in html and b"fetch(" not in html
    assert Path(view.TEMPLATE).read_bytes().count(b"__JOINT_STUDY__") == 1


def test_report_counts_the_branches_separately_even_for_repeated_controllers():
    rule = [0, 1000, [1, 200, 3, 5], 3]
    outcome = {
        "features": [[1000, 200], [999, 201], [1001, 199], [1150, 220]],
        "routed": [3, 5, 3, 3],
        "adaptive": {"outcomes": "W-W-"},
        "fixed": {"outcomes": "-WW-"},
    }
    a, b, c = publish.leaves(rule, outcome)
    assert a["conditions"] == [[0, "<=", 1000], [1, "<=", 200]]
    assert (a["program"], a["starts"], a["adaptive"], a["gains"], a["losses"]) == (3, 1, 1, 1, 0)
    assert (b["program"], b["starts"], b["fixed"], b["gains"], b["losses"]) == (5, 1, 1, 0, 1)
    assert (c["program"], c["starts"], c["adaptive"], c["gains"], c["losses"]) == (3, 2, 1, 0, 0)
    outcome["routed"][1] = 3
    with pytest.raises(ValueError, match="observed decision"):
        publish.leaves(rule, outcome)
    (single,) = publish.leaves(3, outcome)
    assert single["conditions"] == [] and single["starts"] == 4
    assert single["gains"] == single["losses"] == 1


def test_selector_report_preserves_signed_tenths_and_the_original_layout():
    assert publish.frame(10, 982, [2001, 398, -65, 110, 175, 1180, 148, -91]) == {
        "layout": 10,
        "seed": 982,
        "length": 200.1,
        "width": 39.8,
        "pickup": -6.5,
        "fixture": 11.0,
        "turn": 17.5,
        "travel": 118.0,
        "height": 14.8,
        "side": -9.1,
    }


def test_time_for_resumed_jobs_remains_a_lower_bound_in_the_report():
    from joint.paper import minutes

    finished = {"active_s": 59.92, "lower_bound": 0}
    partial = {"active_s": 420.01, "lower_bound": 1}
    assert minutes([finished]) == "1.0"
    assert minutes([finished, partial]) == r"$\geq$7.9"
