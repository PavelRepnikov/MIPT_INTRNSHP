"""The motion warning uses only public inputs and only completed intervals."""

from types import SimpleNamespace

import numpy as np
import pytest

from wrist import advance_scores as scores
from wrist import advance_signal as signal

AXIS = [1, 0, 0]
NEAR = [0, 0, 0]
AWAY = [-20, 0, 0]
PUSH = [0.1, 0, 0, 0, 0, 0, -1]
WAIT = [0] * 7
CASE = {"policy": "source", "scene": 2, "outcome": "truncated"}


def series(steps=5, tip=NEAR, image=NEAR):
    return {"axis": AXIS, "radius": 20, "frames": [[i, tip, image] for i in range(steps + 1)]}


def trial(points, readings, actions):
    truth = {"axis": AXIS, "radius": 20, "tip": points}
    return {r["rule"]: r for r in scores.compare(CASE, readings, truth, actions)}


def test_fifth_command_and_three_requests_are_required():
    commands = [PUSH] * 2 + [WAIT] * 2
    assert not signal.alerts(series(4), commands)["camera"]
    assert not signal.alerts(series(), commands + [WAIT])["camera"]
    hits = signal.alerts(series(), commands + [PUSH])
    assert hits["camera"] == {0: ("wrist", 5)}
    row = trial([NEAR] * 6, series(), commands + [PUSH])["camera"]
    assert row["first_start"] == 0 and row["first_available"] == 5
    assert row["first_result"] == "match" and row["any_match"]


def test_camera_has_priority_and_a_failed_fit_has_an_explicit_fallback():
    acts = [PUSH] * 5
    assert signal.alerts(series(image=None), acts)["camera"][0][0] == "fallback"
    assert signal.alerts(series(tip=AWAY), acts)["camera"][0][0] == "wrist"
    events = signal.alerts(series(image=AWAY), acts)
    assert events["rigid"] and not events["camera"]
    assert not signal.alerts(series(tip=None, image=None), acts)["camera"]


def test_stationary_last_point_does_not_hide_intervening_motion():
    public = series()
    public["frames"][1][0] = 5.01
    acts = [PUSH] * 5
    events = signal.alerts(public, acts)
    assert not events["camera"] and not events["rigid"]
    assert events["without_progress"] == {0: ("wrist", 5.01)}
    truth = [NEAR, [6, 0, 0], NEAR, NEAR, NEAR, NEAR]
    assert trial(truth, series(), acts)["camera"]["first_result"] == "progress"


def test_first_flag_and_any_matching_flag_are_different_estimands():
    rows = trial([AWAY] + [NEAR] * 6, series(6), [PUSH] * 6)
    row = rows["camera"]
    assert row["first_result"] == "vicinity"
    assert row["first_physical"] == 1
    assert row["any_match"]
    summary = scores.summarize([row])
    assert summary["first_matches"] == summary["coverage"] == summary["precision"] == 0
    assert summary["any_matches"] == 1


def test_mismatched_opening_axis_only_changes_the_evaluator_label():
    public = series()
    acts = [PUSH] * 5
    truth = {"axis": [0, 1, 0], "radius": 20, "tip": [NEAR] * 6}
    first = next(scores.compare(CASE, public, truth, acts))
    assert first["first_result"] == "command" and first["first_physical"] is None
    assert first["first_start"] == 0
    assert scores.summarize([first])["coverage"] is None


def test_missing_opening_preserves_the_physical_denominator():
    record = {"axis": None, "radius": None, "frames": [None] * 6}
    comparison = trial([NEAR] * 6, record, [PUSH] * 5)["camera"]
    group = scores.summarize([comparison])
    assert group["physical"] == 1 and group["flagged"] == 0
    assert group["precision"] is None and group["coverage"] == 0
    assert group["median_absolute_difference_mm"] is None
    with pytest.raises(ValueError, match="unique motion"):
        scores.summarize([comparison, comparison])


def test_tool_pose_and_opening_transform_the_tip_into_the_same_units(monkeypatch):
    goal = np.eye(4)
    goal[:3, 3] = [0.1, 0, 0]
    part = SimpleNamespace(half=np.array([0.1, 0.02, 0.02]))
    track = SimpleNamespace(
        grip=np.eye(4),
        finished=False,
        lost=False,
        lifted=True,
        accepted=2,
        travel=0.05,
        width=0.04,
        scene=SimpleNamespace(parts=[part]),
    )
    obs = SimpleNamespace(qpos=np.array([0] * 7 + [0.02, 0.02]))
    measured = np.eye(4)
    measured[:3, 3] = [0.001, 0.002, -0.003]
    monkeypatch.setattr(signal.vision, "track_peg", lambda *args: measured)
    rigid, wrist = signal.tips(obs, np.eye(4), track, goal)
    assert rigid == NEAR and wrist == pytest.approx([1, 2, -3])
    track.lost = True
    assert signal.tips(obs, np.eye(4), track, goal) == (None, None)
    track.lost = False
    track.accepted = 1
    assert signal.tips(obs, np.eye(4), track, goal) == (None, None)


def test_entry_is_a_post_command_state_and_success_can_end_early():
    original = {
        **CASE,
        "job": "job",
        "arm": "phase",
        "rep": 1,
        "steps": "4",
        "trace": "k",
        "gap_mm": "0",
        "outcome": "success",
    }
    positions = [[x, 0, 0] for x in (-20, -90, -70, -30, 0)]
    row = scores.entrance(original, 2, positions)
    assert row["remaining_horizon"] == 98 and row["further_commands"] == 2
    assert row["max_advance_mm"] == 70 and row["gap_at_entry_mm"] == 55
    assert scores.describe([row])["failures"]["n"] == 0
    with pytest.raises(ValueError, match="entry state"):
        scores.entrance(original, 5, positions)


@pytest.mark.parametrize(
    "point,expected",
    [
        ((-10, 30, -30), True),
        ((20, -30, 30), True),
        ((20.001, 0, 0), False),
        ((0, 0, 30.01), False),
    ],
)
def test_vicinity_uses_both_coordinates_and_inclusive_faces(point, expected):
    assert signal.near(point, 20) is expected


def test_public_and_reference_streams_roundtrip_and_bind_actions(tmp_path, monkeypatch):
    from search import logs
    from wrist import advance

    path = tmp_path / "input.json"
    actions = [PUSH] * 5
    record = {
        "policy": "source",
        "episode": {"actions": actions, "seed": 2, "outcome": "truncated"},
    }
    logs.write(path, record)
    original = {**CASE, "steps": 5, "actions_sha256": logs.digest(actions)}
    monkeypatch.setattr(advance, "entries", lambda: [(original, path)])
    key = advance.packet(record, original, advance.version())
    saved = {
        "key": key,
        "public": series(),
        "reference": {"tip": [NEAR] * 6, "axis": AXIS, "radius": 20},
    }
    cache = tmp_path / "cache"
    cache.mkdir()
    logs.write(cache / (key + ".json"), saved)
    folder = tmp_path / "archive"
    expected = [(original, saved, actions)]
    assert list(advance.evidence_packets(folder, cache)) == expected
    assert list(advance.evidence_packets(folder, None)) == expected
    original["actions_sha256"] = "wrong"
    with pytest.raises(ValueError, match="deployment identity"):
        list(advance.evidence_packets(folder, None))


def test_a_success_after_a_warning_still_counts_as_a_flagged_success():
    row = trial([NEAR] * 6, series(), [PUSH] * 5)["camera"]
    data = scores.summarize([{**row, "outcome": "success"}])
    assert data["flagged_successes"] == data["first_matches"] == 1
    assert data["physical"] == data["any_matches"] == 1
