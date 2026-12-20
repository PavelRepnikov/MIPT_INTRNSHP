"""Rebuild the final motor commands from the camera trace and audit the decision table."""

from copy import deepcopy
from dataclasses import astuple
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import robot
from joint import check
from joint.pace import controller, decisions
from joint.pace import design as pace
from search import logs


@pytest.mark.parametrize("updated", (False, True))
@pytest.mark.parametrize("accept", (None, 82, 86))
def test_reconstructed_push_matches_the_frozen_code(monkeypatch, updated, accept):
    entry = logs.read(pace.RECEIPTS["search"])["data"]["choice"]["learned"]
    spec = controller.Pace(**entry["pace"])
    obs = SimpleNamespace(qpos=np.array([0.3, -0.3, 0.1, -2.1, 0.0, 1.7, 0.4, 0, 0]))
    hand = robot.fk(obs.qpos)
    half = np.array([0.09, 0.02, 0.02])
    target = np.eye(4)
    target[:3, 3] = (hand @ np.array([half[0], 0, 0, 1]))[:3] - [0, 0.021, 0.014]
    replay = decisions.Drive(
        SimpleNamespace(
            pace=spec,
            relative=np.eye(4),
            target=target,
            half=half,
            updated=updated,
            recipe={"gap_mm": 49},
        )
    )
    mem = {
        "target": target,
        "peg_half": half,
        "pre_pos": replay.pre,
        "pre_R": target[:3, :3],
        "rel_R": np.eye(3),
        "rel_t": np.zeros(3),
        "R_tool_trans": replay.rotation,
        "tool_pre": replay.pre,
    }

    def mock_fit(frame, pose, sizes):
        if frame.n == accept:
            pose[:3, 3] -= [0, 0.021, 0.014]
            return pose
        return None

    monkeypatch.setattr(robot, "track_peg", mock_fit)
    place = controller.timed(None, astuple(spec), robot)
    for n in range(82, 101):
        obs.n = n
        executed, _ = place(obs, mem, n - 82, 0)
        np.testing.assert_array_equal(replay.predict(obs, n), executed)
    assert replay.start == (accept or 90)
    assert [r["command"] for r in replay.log if r["fit"]] == ([accept] if accept else [])
    assert [r["command"] for r in replay.log] == list(range(82, replay.start + 1))


def test_independent_check_rejects_mistimed_pushes_missing_fits_and_wrong_episodes():
    parent = {
        "rows": [
            {"seed": 117, "lag_mm": 9.0, "error_mm": [9, 0]},
            {"seed": 119, "lag_mm": 8.999, "error_mm": [8.999, 0]},
            {"seed": 121, "lag_mm": None, "error_mm": None},
        ]
    }
    selection = logs.read(pace.RECEIPTS["search"])["data"]
    policy = selection["programs"]["learned"]
    scores = {"learned": {"policy": policy, "outcomes": "W--"}}
    decisions_log = {
        "policy": policy,
        "parent": check.digest(parent),
        "rows": [
            {
                "seed": 117,
                "episode": "e",
                "success": 1,
                "commands_checked": 12,
                "drive": 83,
                "before_mm": [9, 0],
                "readings": [
                    {"fit": False, "command": 82, "error_mm": [8.2, 0]},
                    {"fit": None, "command": 83, "error_mm": [8.1, 0]},
                ],
            }
        ],
    }

    def verify(data):
        check.check_decisions(
            data, parent, selection, scores, {(117, policy): ("W", 93)}, {(117, policy): "e"}
        )

    verify(decisions_log)
    for key, value in (("seed", 119), ("drive", 84), ("episode", "f"), ("commands_checked", 13)):
        bad = deepcopy(decisions_log)
        bad["rows"][0][key] = value
        with pytest.raises(ValueError):
            verify(bad)
    for k, v in (("command", 83), ("fit", None), ("error_mm", [0, 0])):
        bad = deepcopy(decisions_log)
        bad["rows"][0]["readings"][0][k] = v
        with pytest.raises(ValueError, match="alignment readings"):
            verify(bad)
