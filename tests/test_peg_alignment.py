"""The offline audit measures motion before placement and keeps failed fits visible."""

import numpy as np
import pytest

from benchmarks import peg_alignment
from evaluator import robot
from evaluator.vision.geometry import pose, turn


def test_last_stationary_closing_command_is_excluded():
    phase = [0, 1, 1, 1, 1, 2, 3]
    hold = robot.gripper(robot.CLOSE).tolist()
    move = [0.6, 0, 0, 0, 0, 0, -1]
    actions = [move, hold, hold, move, hold, move, move]
    assert peg_alignment.boundaries(phase, actions) == (2, 6)
    with pytest.raises(ValueError):
        peg_alignment.boundaries(phase[:-1], actions[:-1])
    with pytest.raises(ValueError):
        peg_alignment.boundaries(phase, [move] * len(actions))


def test_tip_is_reported_in_the_frame_of_the_measured_opening():
    target = pose(np.array([0.1, 0.2, 0.3]), turn(np.pi / 2))
    held = target @ pose(np.array([-0.15, 0.002, -0.004]))
    size = [0.1, 0.02, 0.02]
    assert peg_alignment._tip(held, size, target) == [-50, 2, -4]


def test_occlusion_is_missing_evidence():
    trials = [{"measured_mm": None}]
    assert peg_alignment.summarize(trials)["median_mm"] is None
    trials.extend([{"measured_mm": [-50, 1, -3]}, {"measured_mm": [-48, 3, -5]}])
    summary = peg_alignment.summarize(trials)
    assert summary["visible"] == 2
    assert summary["median_mm"] == [-49, 2, -4]
    assert len(summary["trials"]) == 3
