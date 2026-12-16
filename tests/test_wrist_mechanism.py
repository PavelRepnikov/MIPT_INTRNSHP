"""An edit can supply the placement function without supplying the entire winner."""

import pytest

from wrist import mechanism


def inputs():
    common = {
        "arm": "phase",
        "slot": "4",
        "rep": "1",
        "job": "p",
        "anchor": "1",
        "placement": "True",
        "policy": "",
        "observations": "5",
        "changed": "0",
        "new_tracker": "False",
        "tracker_calls": "0",
        "gains": "0",
        "losses": "0",
        "lost_lift": "0",
        "status": "invalid",
        "added": "False",
    }
    good = {
        **common,
        "arm": "wrist",
        "job": "w",
        "status": "evaluated",
        "changed": "2",
        "new_tracker": "True",
        "policy": "peg",
        "tracker_calls": "1",
        "gains": "1",
        "added": "True",
        "retained": "True",
    }
    common["retained"] = "False"
    slots = [common, good]
    first = [{"job": j, "rep": "1", "difference": "paragraph", "first": "4"} for j in ("p", "w")]
    choices = [
        {"job": "p", "path": "1", "writer": "1"},
        {"job": "w", "path": "1 4 6", "writer": "4"},
    ]
    runs = [
        {"job": "p", "slot": "1", "validation": "0", "wins": "0"},
        {"job": "w", "slot": "6", "validation": "1", "wins": "2"},
    ]
    motion = {
        "job": "w",
        "slot": "4",
        "changed_from_placement": "True",
        "before_lift": "True",
        "after_lift": "True",
    }
    trials = [motion, {**motion, "before_lift": "False"}]
    programs = [
        {
            "job": "w",
            "slot": "4",
            "full": "peg",
            "candidate": "False",
            "full_native": "6",
            "hidden_native": "1",
            "net": "5",
            "useful": "True",
        }
    ]
    return slots, first, choices, runs, trials, programs


def test_rejected_companion_is_not_an_observed_zero():
    phase, wrist = list(mechanism.edits(*inputs()))
    assert not phase["eligible"] and phase["diagnostic"] is None
    assert phase["camera_net"] is None and not phase["any_win"]
    assert wrist["writer"] and wrist["ancestor"] and not wrist["selected"]
    assert wrist["assessment_wins"] is None and not wrist["positive_assessment"]
    assert wrist["lift_preserved_on_changed"] == 1 and wrist["changed_commands"] == 2
    assert wrist["diagnostic"] == 6 and wrist["hidden"] == 1 and wrist["useful"]
    result = mechanism.comparisons([phase, wrist])
    assert result["pairs"] == 1
    for key in ("useful", "motion_with_lift", "net_gain"):
        assert result["comparisons"][key]["wrist_only"] == 1


def test_first_change_needs_both_arms_even_if_one_proposal_fails():
    values = inputs()
    values[0].pop(0)
    with pytest.raises(ValueError, match="paired opportunities"):
        list(mechanism.edits(*values))
    values = inputs()
    values[-1].clear()
    with pytest.raises(ValueError, match="eligibility"):
        list(mechanism.edits(*values))
