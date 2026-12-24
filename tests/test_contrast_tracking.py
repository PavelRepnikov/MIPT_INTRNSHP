"""Step and episode denominators for the camera diagnostic."""

import pytest

from contrast import tracking


def row(record, reason, pose, points, kept, **extra):
    return {
        "record": record,
        "unit": "one",
        "version": "E.0",
        "step": 5,
        "at_L": 1,
        "same_pose": pose,
        "exit": reason,
        "points": points,
        "kept": kept,
        **extra,
    }


def test_repeated_returns_are_not_independent_trials():
    rows = [
        row("a", "crop", 1, 99, 10),
        row("a", "pose", 1, 110, 110),
        row("a", "crop", 0, 100, 0, step=9, at_L=0),
        row("b", "width", None, 110, 100, version="H.2"),
    ]
    summary = {
        (r["programs"], r["period"], r["pose"]): r for r in tracking.group(rows, ("one", "E"))
    }
    assert len(summary) == 16
    all_runs = summary["all", "all", "all"]
    assert (all_runs["calls"], all_runs["steps"], all_runs["episodes"]) == (4, 3, 2)
    assert all_runs["crop_calls"] == 2
    assert all_runs["crop_steps"] == 2
    assert all_runs["crop_episodes"] == all_runs["pose_episodes"] == 1
    assert (
        all_runs["sparse_calls"] == all_runs["cropped_calls"] == all_runs["empty_crop_calls"] == 1
    )
    assert summary["all", "at_L", "unknown"]["width_episodes"] == 1
    assert summary["reply46", "at_L", "same"]["calls"] == 2
    assert summary["reply46", "at_L", "all"]["episodes"] == 1
    assert summary["reply46", "at_L", "different"]["episodes"] == 0
    assert summary["reply46", "all", "unknown"]["calls"] == 0


def test_rejects_mislabeled_returns():
    with pytest.raises(ValueError, match="known return"):
        tracking.counts([row("a", "unobserved", None, 101, 101)])
    with pytest.raises(ValueError, match="spatial"):
        tracking.counts([row("a", "pose", 1, 101, 99)])
