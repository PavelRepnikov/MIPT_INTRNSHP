"""Exercise the paired denominators, ranking curves, tracker counts and prefix tests."""

from copy import deepcopy

import pytest

from evaluator import simulator as sim
from report import entry_feedback
from study import design
from wrist import analysis, capture, protocol


def _panel(seeds, wins, checkpoint=10):
    return {
        "checkpoint": checkpoint,
        "slot": 2,
        "policy": "x",
        "wins": wins,
        "trials": [
            {"scene": s, "outcome": "success" if i < wins else "truncated"}
            for i, s in enumerate(seeds)
        ],
    }


def _data():
    plan = protocol.schedule()
    panels = plan["panels"][sim.PEG]
    data = {"manifest": {"identity": {"plan": plan}}, "validation": {}, "test": {}}
    for job in design.jobs(plan):
        n = 0
        if job.condition == "wrist" and job.repetition in (1, 2):
            n = 5 if job.repetition == 1 else 45
        if job.condition == "phase" and job.repetition == 3:
            n = 4
        data["test"][job.key] = _panel(panels["test"], n)
        val = {
            "selected": {"slot": 2, "policy": "x", "checkpoint": 10},
            "curve": [
                _panel(panels["validation"], 0, 5),
                _panel(panels["validation"], 20 if n else 0),
            ],
        }
        data["validation"][job.key] = val
    return data


def test_matched_estimate_and_area():
    data = _data()
    result = analysis.estimate(data)
    assert result == analysis.estimate(data)
    pair = result["wrist-phase"]
    assert pair["test"]["effect_pp"] == pytest.approx(100 * 46 / 1800)
    assert (pair["test"]["wins"], pair["test"]["ties"], pair["test"]["losses"]) == (2, 37, 1)
    assert pair["test"]["leave_one_out_pp"][1] == pytest.approx(100 / (39 * 45))
    assert pair["auc"]["effect_pp"] == pytest.approx(25 / 40)
    assert pair["any"]["effect_pp"] == pytest.approx(2.5)
    assert pair["five"]["effect_pp"] == pytest.approx(5)
    assert result["phase-fresh"]["test"]["effect_pp"] == pytest.approx(400 / 1800)


def test_changed_choice_or_seed_order_is_rejected():
    data = _data()
    row = next(iter(data["test"].values()))
    row["slot"] = 3
    with pytest.raises(ValueError, match="frozen"):
        analysis.estimate(data)
    row["slot"] = 2
    row["trials"].reverse()
    with pytest.raises(ValueError, match="layouts"):
        analysis.estimate(data)


def test_tracker_calls_are_limited_to_direct_placement_calls():
    code = b"""def grasp():
    robot.track_peg(x)
def place():
    # robot.track_peg()
    alias = robot.track_peg
    return robot.track_peg(obs, grip, half), alias(obs)
"""
    assert analysis.direct(code) == 1
    assert analysis.direct(b"def place(): return 'robot.track_peg()'") == 0
    with pytest.raises(ValueError):
        analysis.direct(b"def grasp(): pass")


def test_missing_or_longer_actions_are_not_a_change_in_an_issued_command():
    reading = capture.encode(entry_feedback.Entry(3, "occluded"))
    before = {
        "cost": {capture.FIELD: reading},
        "diagnosis": {},
        "driver": [0, 1, 2, 3],
        "episode": {
            "actions": [[i] for i in range(4)],
            "state_hashes": list(range(5)),
            "layout_hash": "sample",
            "reset_sensor_hash": "start",
            "seed": 123,
            "milestones": {"lifted": 2},
            "outcome": "truncated",
        },
    }
    after = deepcopy(before)
    after["episode"]["actions"].append([5])
    after["episode"]["state_hashes"].append(5)
    result = analysis.motion(before, after)
    assert result["length_only"] and not result["changed_from_placement"]
    after["episode"]["actions"][3] = [-1]
    result = analysis.motion(before, after)
    assert result["change"] == 3 and result["changed_from_placement"]
    after["episode"]["state_hashes"][3] = -1
    with pytest.raises(ValueError, match="states"):
        analysis.motion(before, after)
    after["episode"]["seed"] = 42
    with pytest.raises(ValueError, match="Unmatched"):
        analysis.motion(before, after)
