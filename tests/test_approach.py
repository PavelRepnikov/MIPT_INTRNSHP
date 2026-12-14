"""Private diagnostics are computed on the original trials after the H3 score is sealed."""

from contextlib import closing

import numpy as np
import pytest

from evaluator import simulator as sim
from report import approach
from search import logs


def test_gap_is_the_distance_to_the_acceptance_region():
    assert approach.gap_mm((-0.015, 0.02, -0.02), 0.02) == 0
    assert approach.gap_mm((0.2, 0, 0), 0.02) == 0
    assert approach.gap_mm((-0.018, 0, -0.024), 0.02) == pytest.approx(5)
    assert approach.gap_mm((-0.015, -0.023, 0.024), 0.02) == pytest.approx(5)
    with pytest.raises(ValueError, match="measurement"):
        approach.gap_mm((np.nan, 0, 0), 0.02)


def _example():
    trials, observations = [], []
    for index, (phase, offsets) in enumerate(
        [
            ("parent", [12, 14, "fault"]),
            ("grasp", [9, 14, 21]),
            ("place", [19, 13, 7]),
            ("grasp", [None] * 3),
        ]
    ):
        for scene, d in enumerate(offsets):
            executed = d is not None
            row = {
                "job": "fixture",
                "index": index,
                "scene": scene,
                "outcome": ("policy_error" if d == "fault" else "truncated") if executed else "",
                "steps": 2 if executed else 0,
            }
            trials.append(
                {
                    **row,
                    "phase": phase,
                    "status": "evaluated" if executed else "invalid",
                    "flagged": 1,
                    "success": 0,
                    "executed": int(executed),
                }
            )
            if executed:
                observations.append(
                    {
                        **row,
                        "nearest_mm": 1 if d == "fault" else d,
                        "closest_step": 2,
                        "camera_contact": int(scene == 0),
                        "finger_contact": int(phase == "grasp"),
                    }
                )
    return trials, observations


def test_comparison_uses_same_scene_keeps_assignment_and_excludes_faulted_pairs(tmp_path):
    trials, observations = _example()
    data = {"design_sha256": "example"}
    result = approach.record(data, trials, observations)
    output = tmp_path / "post.json"
    approach.save(output, result)
    with pytest.raises(FileExistsError):
        approach.save(output, result)
    assert approach.verify(output, data, trials) == result
    groups = result["groups"]
    assert groups["unflagged"]["grasp"]["median_mm"] is None
    assert groups["flagged"]["parent"]["complete_pairs"] == 2
    assert groups["flagged"]["grasp"] == {
        "assigned": 6,
        "executed": 3,
        "complete_pairs": 2,
        "median_mm": 11.5,
        "closer": 1,
        "unchanged": 1,
        "farther": 0,
        "median_change_mm": -1.5,
        "camera_contact": 1,
        "finger_contact": 2,
    }
    assert groups["flagged"]["place"]["farther"] == 1
    assert groups["flagged"]["place"]["median_change_mm"] == 3
    with pytest.raises(ValueError, match="differ"):
        approach.verify(output, {"design_sha256": "other"}, trials)
    with pytest.raises(ValueError, match="exactly once"):
        approach.summarize(trials, observations[:-1])
    with pytest.raises(ValueError, match="exactly once"):
        approach.summarize(trials, [*observations, observations[0]])
    with pytest.raises(ValueError, match="disagrees"):
        approach.summarize(trials, [{**observations[0], "steps": 1}, *observations[1:]])
    replacement = logs.read(output)
    replacement["groups"]["flagged"]["parent"]["median_mm"] = 0
    logs.write(output, replacement)
    with pytest.raises(ValueError, match="differ"):
        approach.verify(output, data, trials)


@pytest.mark.sim
def test_native_success_and_contact_control_in_maniskill(tmp_path):
    from benchmarks import repair_pilot

    with closing(approach.PegReplay(sim.make_env(sim.PEG, False), tmp_path)) as env:
        for i, case in enumerate(("aligned", "forward")):
            result = repair_pilot.episode(env, case, 0)
            row = env.measurement("test", i, result["episode"])
            assert (row["nearest_mm"] == 0) == result["success"] == (case == "aligned")
            assert row["finger_contact"] == (case == "forward")
            assert 0 < row["closest_step"] <= row["steps"]
