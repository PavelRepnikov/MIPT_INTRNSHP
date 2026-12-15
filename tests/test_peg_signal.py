from types import SimpleNamespace as Record

import numpy as np
import pytest

from evaluator.vision.geometry import pose, turn
from report import peg_signal as signal


def example():
    return {
        "policy": "parent",
        "episode": {"seed": 73},
        "driver": [0, 1, 2, 3, 3],
        "diagnosis": {
            "entry_tick": 3,
            "stable": False,
            "clearance": {"result": "outside_approach"},
        },
    }


def sample():
    return {
        "entry": 3,
        "elapsed_s": 0.2,
        "reason": "measured",
        "rigid": {"world": [-15, 0, 20], "offset": [2, 4]},
        "wrist": {"world": [-12, 0, 20], "offset": [5, 4]},
        "reference": {"world": [-12, 0, 21], "offset": [6, 4]},
    }


def test_orange_tip_and_transverse_axes_are_expressed_in_the_opening_frame():
    goal = pose([0.01, 0.2, 0.3], turn(np.pi / 2))
    peg = pose([0.015, 0.07, 0.314], turn(np.pi / 2))
    assert signal.tip(peg, 0.1, goal) == {"world": [15, 170, 314], "offset": [-5, 14]}


def test_frame_preceding_first_placement_only(monkeypatch):
    replay = object.__new__(signal.Replay)
    replay.driver = example()["driver"]
    replay.sample = None

    def advance(obs):
        advance.tick += 1

    advance.tick = -1
    replay.observer = advance
    replay.monitor = lambda obs: None
    seen = []

    def measure(obs, observer):
        seen.append((observer.tick, obs))
        return {"reason": "occluded"}

    monkeypatch.setattr(signal, "measure", measure)
    for i in range(6):
        replay.inspect(f"image{i}", None)
    assert seen == [(3, "image3")]
    assert replay.sample == {"entry": 3, "reason": "occluded"}


def test_only_public_grip_camera_and_kinematics_are_needed(monkeypatch):
    obs = Record(qpos=[0.018, 0.018])
    scene = Record(goals=[np.eye(4)], parts=[Record(half=[0.11, 0.018, 0.018])])
    track = Record(
        scene=scene,
        grip=pose([0, 0.025, 0]),
        lifted=True,
        finished=False,
        lost=False,
        accepted=2,
        travel=0.045,
        width=0.036,
    )
    observer = Record(track=track, profile=Record(fk=lambda q: pose([0, 0.04, 0.1])))

    def wrist(frame, expected, half):
        np.testing.assert_allclose(expected, pose([0, 0.015, 0.1]))
        assert frame is obs and half == scene.parts[0].half
        return pose([0, 0.02, 0.11])

    monkeypatch.setattr(signal.vision, "track_peg", wrist)
    result = signal.measure(obs, observer)
    assert result["rigid"]["offset"] == [15, 100]
    assert result["wrist"]["offset"] == [20, 110]
    track.accepted = 1
    assert signal.measure(obs, observer)["reason"] == "unverified_transport"
    track.accepted = 2
    track.width = 0.023
    assert signal.measure(obs, observer)["reason"] == "width_changed"
    track.finished = True
    assert signal.measure(obs, observer)["reason"] == "no_grip"


def test_repeated_requests_do_not_weight_measurement_accuracy():
    row = signal.describe(example(), sample())
    assert row["prior"] == "outside"
    assert row["wrist_mm"] == 1 and row["rigid_mm"] == 4 and row["size_mm"] == 3
    assert row["wrist_world_mm"] == 1 and row["delta_y_mm"] == 3 and row["delta_z_mm"] == 0
    absent = signal.describe(example(), {"entry": 3, "elapsed_s": 1, "reason": "occluded"})
    whole = signal.summarize([row, absent])
    assert (whole["layouts"], whole["pairs"], whole["large"]) == (2, 1, 1)
    assert whole["offset"]["improved"] == 1
    assert whole["offset"]["wrist_within"] == 1 and whole["offset"]["rigid_within"] == 0
    assert whole["offset"]["median_decrease_mm"] == 3
    assert signal.summarize([absent])["world"]["median_rigid_mm"] is None
    parents = [
        {"job": "a", "pairs": 2, "uses": 4},
        {"job": "a", "pairs": 5, "uses": 2},
        {"job": "b", "pairs": 1, "uses": 7},
    ]
    assert signal.reach(parents, "pairs") == {"parents": 2, "requests": 6, "searches": 1}


@pytest.mark.parametrize(
    "bad",
    [
        {"entry": 4},
        {"reason": "no_command"},
        {"reason": "occluded"},
        {"elapsed_s": 0},
        {"reference": {"world": [1, 2, 3], "offset": [4]}},
    ],
)
def test_rejects_misaligned_or_incomplete_vectors(bad):
    with pytest.raises(ValueError):
        signal.describe(example(), {**sample(), **bad})
