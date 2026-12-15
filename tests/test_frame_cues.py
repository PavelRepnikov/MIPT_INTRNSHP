"""Properties of the retrospective ToolHang signal and its separate development estimate."""

import copy
from types import SimpleNamespace as Record

import numpy as np
import pytest

from evaluator import simulator as sim
from report import cue_eval, cue_plan, cue_replay, frame_cues
from search import logs
from study import design


def test_temporal_pairs_need_one_grip_exact_spacing_and_no_lookahead():
    monitor = {"events": {"lift": 24}}
    checks = [
        [12, 1, True],
        [17, 3, False],
        [23, 3, False],
        [28, 3, False],
        [33, 3, True],
        [38, 3, True],
    ]
    assert frame_cues.events(monitor, None, checks[:3])["tentative"] is None
    signals = frame_cues.events(monitor, 33, checks)
    assert signals == {"lift": 24, "carry": None, "strict": 33, "tentative": 28, "shaft": 33}
    assert frame_cues.events(monitor, None, [[4, 1, True], [9, 1, False]])["shaft"] == 9


def test_shaft_uses_original_count_tolerance_and_fraction():
    points = np.tile([0.080, 0, 0], (20, 1))
    assert not frame_cues.shaft_support(points[:11])
    assert frame_cues.shaft_support(points[:12])
    points[:3, 1] = 0.008
    assert frame_cues.shaft_support(points)
    points[3, 2] = 0.007
    assert not frame_cues.shaft_support(points)
    points[3, 2] = 0.021
    assert not frame_cues.shaft_support(points)
    assert not frame_cues.shaft_support(np.empty((0, 3)))


def test_signal_requires_predicted_rise_and_forgets_the_old_grip(monkeypatch):
    q = frame_cues.Signals()
    scene = Record(name="frame", pickup=np.eye(4))
    hand = np.eye(4)
    track = Record(scene=scene, lifted=False, grip=np.eye(4), last_tick=-1)

    class Observer:
        tick = 0
        profile = Record(fk=lambda _: hand)

        def __call__(self, _):
            self.tick += 5
            self.track = track
            self.track.last_tick = self.tick

    q.observer = Observer()
    q.monitor = lambda _: None
    monkeypatch.setattr(frame_cues, "visible_shaft", lambda *_: True)
    obs = Record(qpos=np.zeros(9))
    hand[2, 3] = 0.0249
    q(obs)
    assert not q.checks
    hand[2, 3] = 0.025
    q(obs)
    track.grip = np.eye(4)
    q(obs)
    track.lifted = True
    q(obs)
    assert q.strict == 20
    assert q.checks == [[10, 1, True], [15, 2, True], [20, 2, True]]
    assert frame_cues.events({"events": {}}, None, q.checks)["tentative"] == 20


def record():
    saved = {
        "policy": "a",
        "monitor": {"events": {"lift": 19, "carry": 22}},
        "episode": {
            "seed": 3,
            "actions": [0] * 26,
            "milestones": {"frame_lifted": 20},
            "outcome": "truncated",
        },
    }
    value = {
        "monitor": copy.deepcopy(saved["monitor"]),
        "seconds": 1.0,
        "positive": [20, 21],
        "strict": None,
        "diagnosis": None,
        "checks": [[16, 1, False], [21, 1, True]],
    }
    return saved, value


def test_episode_detection_and_coincidence_are_separate():
    saved, trace = record()
    positive = cue_replay.describe(saved, trace)
    assert positive["frame"] and not positive["lift_during"] and positive["tentative_during"]
    saved["episode"]["milestones"] = {"tool_lifted": 19}
    trace["positive"] = []
    negative = cue_replay.describe(saved, trace)
    summary = cue_replay.confusion([positive, negative], "lift")
    assert summary == {
        "n": 2,
        "tp": 1,
        "fp": 1,
        "fn": 0,
        "tn": 0,
        "during_lift": 0,
        "false_with_wrench": 1,
    }
    assert cue_replay.confusion([positive, negative], "shaft")["during_lift"] == 1
    assert cue_replay.confusion([positive, negative], "strict")["fn"] == 1


@pytest.mark.parametrize(
    "key, value",
    [
        ("positive", [19]),
        ("positive", [20, 27]),
        ("checks", [[16, 1, False], [20, 1, True]]),
        ("strict", 18),
        ("monitor", {"events": {}}),
        ("diagnosis", {"reason": "other"}),
    ],
)
def test_bad_streams_cannot_supply_feedback(key, value):
    saved, trace = record()
    trace[key] = value
    with pytest.raises(ValueError):
        cue_replay.describe(saved, trace)


def group():
    return {
        "job": "one",
        "repetition": 1,
        "method": "phase",
        "original": 2,
        "candidates": [
            {"slot": 2, "policy": "x", "successes": 1, "progress": 9},
            {"slot": 3, "policy": "y", "successes": 1, "progress": 8},
            {"slot": 4, "policy": "z", "successes": 0, "progress": 10},
        ],
    }


def test_ranking_only_breaks_native_ties_and_must_match_archive():
    g = group()
    counts = {2: 1, 3: 2, 4: 8}
    assert cue_eval.leaders(g, counts)["alternative"]["slot"] == 3
    assert not cue_eval.leaders(g, dict.fromkeys(counts, 8))["changed"]
    with pytest.raises(ValueError, match="counts"):
        cue_eval.leaders(g, {2: 0})
    g["original"] = 3
    with pytest.raises(ValueError, match="original leader"):
        cue_eval.leaders(g, counts)


def test_faults_cannot_cast_a_vote_and_private_labels_do_not_rank():
    g = group()
    observations = []
    for r in g["candidates"]:
        for s in design.main_plan()["panels"][sim.TOOLHANG]["search"]:
            observations.append(
                {
                    "job": "one",
                    "slot": r["slot"],
                    "policy": r["policy"],
                    "scene": s,
                    "valid": r["slot"] != 3,
                    "tentative": 10 if r["slot"] == 3 else None,
                    "frame": r["slot"] == 3,
                }
            )
    plan = {"groups": [g]}
    first = cue_eval.choices(plan, observations)
    assert not first["groups"][0]["changed"]
    assert cue_eval.choices(plan, [{**r, "frame": not r["frame"]} for r in observations]) == first
    assert cue_eval.choices(plan, [{**r, "valid": True} for r in observations])["groups"][0][
        "changed"
    ]


def test_all_programs_all_layouts_including_missing_trials_and_tied_jobs():
    g = group()
    panels = {sim.TOOLHANG: [100, 101]}
    plan = {"panels": panels, "groups": [g], "schedule": g["candidates"]}
    pairs = [cue_eval.leaders(g, {2: 1, 3: 2, 4: 8})]
    trials = [
        {
            "policy": p,
            "scene": s,
            "events": {"frame_lifted": 3} if p == "y" and s == 100 else {},
            "outcome": "interrupted" if p == "y" and s == 101 else "truncated",
        }
        for p in "xyz"
        for s in panels[sim.TOOLHANG]
    ]
    programs, jobs = cue_eval.compare(plan, pairs, trials)
    assert len(programs) == 3 and jobs[0]["lift_delta_pp"] == 50 and jobs[0]["fault_delta_pp"] == 0
    with pytest.raises(ValueError, match="development trials"):
        cue_eval.compare(plan, pairs, trials[:-1])
    blocks = [
        {**jobs[0], "repetition": i, "method": m} for i in range(1, 6) for m in design.METHODS
    ]
    blocks[0].update(changed=False, lift_delta_pp=0, alternative_lift=0)
    summary = cue_eval.summarize(blocks)
    assert summary["changed"] == 24
    assert summary["lift"]["blocks_pp"] == [40, 50, 50, 50, 50]
    assert summary["lift"]["effect_pp"] == 48
    assert summary["lift"]["original_missed"] == 25
    assert summary["lift"]["alternative_missed"] == 1
    with pytest.raises(ValueError, match="methods"):
        cue_eval.summarize(blocks[:-1])


def test_fresh_layouts_are_disjoint_and_repeatable():
    panel = cue_plan.layouts()
    registered = {s for t in design.main_plan()["panels"].values() for p in t.values() for s in p}
    assert len(set(panel)) == len(panel) == 20 and panel == cue_plan.layouts()
    assert min(panel) >= 128 and set(panel).isdisjoint(registered)


def test_offline_verification_checks_all_observations_and_assignments(tmp_path, monkeypatch):
    saved, trace = record()
    path = tmp_path / "source.json"
    logs.write(path, saved)
    groups = {"k": [("one", 1, path), ("two", 4, path)]}
    plan = tmp_path / "plan.json"
    logs.write(plan, {"name": "sample"})
    monkeypatch.setattr(cue_plan, "PLAN", plan)
    sample = {
        "identity": {"plan": logs.digest(logs.read(plan)), "streams": logs.digest(["k"])},
        "timer": {"running": False, "active_s": 1.0},
        "samples": {"k": {**trace, "key": "k"}},
    }
    monkeypatch.setattr(cue_replay, "collect", lambda *args: sample)
    output = tmp_path / "results"
    values = cue_replay.audit(groups, tmp_path, tmp_path / "cache", output)
    assert len(values) == 2 and cue_replay.audit(groups, tmp_path, None, output) == values
    path = output / "episodes.csv"
    path.write_text(path.read_text().replace(",two,", ",other,"))
    with pytest.raises(ValueError, match="episodes"):
        cue_replay.audit(groups, tmp_path, None, output)
