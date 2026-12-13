"""A pre-placement fit may use the last transport frames only."""

from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import peg_alignment
from evaluator import simulator as sim
from evaluator.policy import Observation
from evaluator.vision.geometry import pose, turn
from search.repair import tracking
from search.repair.geometry import Scene, box


def _frame(tick, width=0.04):
    q = np.zeros(9)
    q[0] = tick
    q[-2:] = width / 2
    return Observation(q, np.zeros(9), {})


def _track():
    scene = Scene(
        "peg",
        np.eye(4),
        (box([0, 0, 0], [0.1, 0.02, 0.02]),),
        goals=(np.eye(4),),
        staging=np.zeros(3),
    )
    track = tracking.Track(scene)
    track.approached = track.lifted = track.placed = True
    track.grip = np.eye(4)
    track.width = 0.04
    track.accepted = 3
    track.travel = 0.2
    track.pickup_q = _frame(1).qpos
    return track


def _observer():
    observer = tracking.Diagnosis(sim.PEG, camera=True, entry=True)
    observer.profile = SimpleNamespace(fk=lambda q: pose([-0.15, 0, 0]))
    observer.track = _track()
    observer.phases = [0, 1]
    return observer


def _feed(observer, n=4):
    for tick in range(3, 3 + n):
        observer.phases.append(2)
        observer.entry.observe(_frame(tick), observer.phases, observer.track, observer.profile)
    observer.phases.append(3)
    observer.entry.observe(_frame(3 + n, 0), observer.phases, observer.track, observer.profile)


def test_entry_ignores_later_slip_and_never_uses_a_post_placement_frame(monkeypatch):
    observer = _observer()
    seen = []

    def fit(frame, expected, half):
        seen.append(int(frame.qpos[0]))
        return expected @ pose([0.001, 0, 0])

    def assess(scene, grasp, width, profile, pickup, end, *, camera):
        assert camera and pickup[0] == 1 and end[0] == 6 and width == 0.04
        np.testing.assert_allclose(grasp, pose([-0.001, 0, 0]), atol=1e-10)
        return {"result": "redirect"}, 14

    monkeypatch.setattr(tracking.vision, "track_peg", fit)
    monkeypatch.setattr(tracking.clearance, "assess", assess)
    _feed(observer)
    observer.track.slip = True
    observer.phases.append(3)
    observer.entry.observe(_frame(8, 0), observer.phases, observer.track, observer.profile)
    assert seen == [4, 6] and not observer.entry.frames
    report, cost = observer.finish("truncated", {})
    assert report["measurement"] == "placement_entry" and report["entry_tick"] == 6
    assert report["stable"] and report["terminal_hold"] == "slip"
    assert report["grasp_mm"] == [-1, 0, 0]
    assert report["clearance"]["result"] == "redirect" and cost["ik_calls"] == 14
    assert observer.track.result(observer.profile)[0]["clearance"]["result"] == "slip"


@pytest.mark.parametrize(
    ("issue", "reason"),
    [
        ("hidden", "entry_occluded"),
        ("front", "outside_approach"),
        ("short", "outside_approach"),
        ("side", "outside_approach"),
        ("translation", "entry_slip"),
        ("rotation", "entry_slip"),
        ("width", "width_changed"),
        ("unverified", "unverified_transport"),
        ("lost", "lost_hold"),
        ("unseen", "missing_geometry"),
        ("too_few", "short_transport"),
    ],
)
def test_entry_abstains_without_using_terminal_evidence(monkeypatch, issue, reason):
    observer = _observer()
    track = observer.track
    if issue == "width":
        track.width = 0.05
    if issue == "unverified":
        track.travel = 0.02
    if issue == "lost":
        track.finished = True
    if issue == "unseen":
        track.scene.goals = ()

    def fit(frame, expected, half):
        if frame.qpos[0] == 4:
            return expected
        if issue == "hidden":
            return None
        if issue == "rotation":
            return expected @ pose([0, 0, 0], turn(np.deg2rad(6)))
        shift = {
            "translation": [0.009, 0, 0],
            "front": [0.051, 0, 0],
            "short": [-0.020, 0, 0],
            "side": [0, 0.080, 0],
        }
        return expected @ pose(shift[issue])

    monkeypatch.setattr(tracking.vision, "track_peg", fit)
    _feed(observer, 2 if issue == "too_few" else 4)
    report, cost = observer.finish("truncated", {})
    assert not report["stable"] and report["terminal_hold"] == "stable"
    assert report["clearance"] == {"result": reason}
    assert cost["ik_calls"] == 0
    assert observer.finish("success", {})[0]["first"] is None
    assert "clearance" not in observer.finish("policy_error", {})[0]


def test_requires_peg_camera_and_executed_placement():
    for task, camera in ((sim.PEG, False), (sim.PROCEDURAL, True)):
        with pytest.raises(ValueError, match="camera-aware"):
            tracking.Diagnosis(task, entry=True, camera=camera)
    observer = _observer()
    observer.phases.append(2)
    report, cost = observer.finish("truncated", {})
    assert report["first"] == "transport" and "measurement" not in report
    assert cost["ik_calls"] == 0


def test_audit_votes_use_entry_stability_only_and_keep_abstentions():
    rows = [
        {
            "scene": i,
            "first": "place",
            "outcome": "truncated",
            "stable": False,
            "camera": "slip",
            "entry": {"stable": i < 2, "result": "redirect" if i < 2 else "entry_occluded"},
        }
        for i in range(4)
    ]
    assert not peg_alignment.review(rows, "entry")["redirect"]
    assert peg_alignment.review(rows[:3], "entry")["redirect"]
    assert not peg_alignment.review(rows[:3], "camera")["redirect"]
