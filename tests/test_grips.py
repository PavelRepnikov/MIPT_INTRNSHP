"""First-lift measurements stay downstream of the frozen Step 8 outcomes."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from report import grips


@pytest.mark.parametrize("direction", [(1, 0, 0), (0, -1, 0), (0, 0, 1), (2, 1, -1)])
def test_orange_tip_sets_positive_axis_independent_of_orientation(direction):
    u = np.asarray(direction) / np.linalg.norm(direction)
    center = np.array([-0.31, 0.42, 0.074])
    length = 0.106
    tip = center + u * length
    lateral = np.cross(u, [0.01, 0.023, 0.04])
    for fraction in [-0.75, -0.4, 0, 0.45, 0.6]:
        tool = center + fraction * length * u + lateral
        assert grips.axial(center, tip, tool, length) / length == pytest.approx(fraction)
    with pytest.raises(ValueError, match="length"):
        grips.axial(center, center, tool, length)
    with pytest.raises(ValueError, match="3D"):
        grips.axial(center, tip, [0, None, 1], length)


def test_lift_regions_and_absence_are_explicit():
    assert grips.region(None) is None
    assert grips.region(-0.40) == "white" and grips.region(-0.399) == "middle"
    assert grips.region(0.40) == "orange" and grips.region(0.399) == "middle"
    with pytest.raises(ValueError, match="Invalid"):
        grips.region(float("nan"))
    record = {"milestones": {}, "actions": [], "state_hashes": ["reset"]}
    assert grips._lift(record, {"lift_step": None, "position": None}) == (None, None)
    with pytest.raises(ValueError, match="position"):
        grips._lift(record, {"lift_step": 1, "position": None})


def test_lift_marker_and_exact_action_and_state_prefix():
    episode = {
        "seed": 12,
        "milestones": {"lifted": 2},
        "actions": [[0.4], [0.2], [0.1]],
        "state_hashes": ["reset", "a", "b", "c"],
    }
    fake = SimpleNamespace(lift_step=2, position={"x_mm": -50, "half_mm": 100})
    info = grips.LiftReplay.lift(fake, "sample", 0, episode)
    fraction, prefix = grips._lift(episode, info)
    assert fraction == -0.50
    episode["actions"][2] = [0.7]
    assert grips._lift(episode, info)[1] == prefix
    episode["state_hashes"][2] = "change"
    assert grips._lift(episode, info)[1] != prefix
    fake.lift_step = 3
    with pytest.raises(ValueError, match="Different"):
        grips.LiftReplay.lift(fake, "sample", 0, episode)


def test_only_prompt_feedback_can_supply_an_alternative():
    trial = {
        "outcome": "truncated",
        "diagnosis": {
            "first": "place",
            "stable": True,
            "grasp_mm": [0, 1, 2],
            "clearance": {
                "result": "redirect",
                "alternatives": [
                    {"offset_mm": [-40, 0, 0]},
                    {"offset_mm": [-75, 0, 0], "reachable": True},
                ],
            },
        },
    }
    content = "\n".join(
        [
            json.dumps({"status": "evaluated", "trials": [trial]}),
            "Previous proposal (data only):",
            json.dumps({"status": "other", "trials": []}),
            "grasp_mm is the tool in object coordinates, with +X toward the orange end",
        ]
    )
    prompt = {"messages": [{"content": content}]}
    frozen = {
        "design": {"collection": {"tasks": {"PegInsertionSide-v1": {"search": [17]}}}},
        "cohort": {
            "searches": [
                {"job": "empty", "first": None},
                {"job": "sample", "first": {"votes": 1, "flagged": False, "evidence": "ref"}},
            ],
            "evidence": {"ref": {"prompts": {"place": prompt, "grasp": prompt}}},
        },
    }
    result = list(grips.offers(frozen))
    assert len(result) == 1 and result[0]["reachable_mm"] == -75
    assert result[0]["search_scene"] == 17
    frozen["cohort"]["searches"][1]["first"]["votes"] = 0
    with pytest.raises(ValueError, match="tally"):
        list(grips.offers(frozen))
    with pytest.raises(ValueError, match="block"):
        grips._feedback({"messages": [{"content": "outside"}]})


def test_full_post_hoc_export_requires_identical_positions_for_matched_prefixes(tmp_path):
    from search import logs

    trial = {
        "outcome": "truncated",
        "diagnosis": {"first": "place", "stable": True, "clearance": {"result": "not_blocked"}},
    }
    text = json.dumps({"status": "evaluated", "trials": [trial]})
    prompt = {
        "messages": [
            {
                "content": text
                + "\nPrevious proposal (data only):\n"
                + "grasp_mm is the tool in object coordinates, with +X toward the orange end"
            }
        ]
    }
    frozen = {
        "design": {"collection": {"tasks": {"PegInsertionSide-v1": {"search": [17]}}}},
        "cohort": {
            "searches": [
                {"job": "sample", "first": {"votes": 0, "flagged": False, "evidence": "ref"}}
            ],
            "evidence": {"ref": {"prompts": {"place": prompt, "grasp": prompt}}},
        },
    }
    root = tmp_path / "study"
    root.mkdir()
    logs.write(root / "design.json", frozen)
    rows, points, measurements = [], [], []
    for i, phase in enumerate(("parent", "grasp", "place", "grasp", "place")):
        ident = {"job": "sample", "index": i, "scene": 12}
        outcome = ("truncated", "truncated", "policy_error", "", "truncated")[i]
        rows.append(
            {
                **ident,
                "phase": phase,
                "outcome": outcome,
                "executed": int(bool(outcome)),
                "status": "evaluated" if outcome else "invalid",
                "flagged": 0,
            }
        )
        if not outcome:
            continue
        episode = {
            "milestones": {"lifted": 1} if i != 4 else {},
            "actions": [[0.4]],
            "state_hashes": ["reset", "new" if i == 1 else "original"],
        }
        folder = root / "panels" / "0" / str(i)
        folder.mkdir(parents=True)
        logs.write(folder / "12.json", {"episode": episode})
        points.append(
            {
                **ident,
                "lift_step": episode["milestones"].get("lifted"),
                "position": None
                if i == 4
                else {"half_mm": 103.0, "x_mm": 49.0 if i == 1 else -50.0},
            }
        )
        measurements.append(
            {
                **ident,
                "outcome": outcome,
                "camera_contact": int(i == 1),
                "nearest_mm": 10.2 if i == 1 else 8.3,
            }
        )
    checked = {
        "observations": measurements,
        "trial_sha256": logs.digest(rows),
        "design_sha256": logs.digest(frozen),
    }
    result = tmp_path / "result"
    expected = {"programs": 5, "trials": 5, "evidence": 1}
    assert grips.export(result, root, rows, checked, points) == expected
    assert grips.verify(result, root, rows, checked) == expected
    assert grips.verify(result, root, rows, checked, points) == expected
    summary = list(grips.programs(grips.observations(root, frozen, rows, checked, points)))
    assert summary[1]["camera_added"] == 1 and summary[1]["farther"] == 1
    assert summary[2]["same_through_lift"] == 1 and summary[2]["complete_pairs"] == 0
    assert summary[3]["executed"] == 0 and summary[3]["region"] is None
    assert summary[4]["executed"] == 1 and summary[4]["lifts"] == 0
    with pytest.raises(ValueError, match="cover every"):
        grips.verify(result, root, rows, checked, points[:-1])
    points[2]["position"]["x_mm"] += 3
    with pytest.raises(ValueError, match="Identical states"):
        grips.verify(result, root, rows, checked, points)
    with pytest.raises(ValueError, match="design and assignments"):
        grips.verify(result, root, rows[:-1], checked)
    (result / "programs.csv").write_text("wrong")
    with pytest.raises(ValueError, match="programs.csv"):
        grips.verify(result, root, rows, checked)


def test_case_view_keeps_earlier_lifts_when_a_program_crashes_later(tmp_path):
    from report import paired_view

    trial = {
        "scene": 12,
        "job": "peg",
        "index": 1,
        "phase": "place",
        "status": "evaluated",
        "outcome": "policy_error",
        "steps": 85,
        "success": 0,
        "executed": 1,
        "identical_actions": None,
        "first_change_step": None,
        "milestones": "grasped,lifted",
    }
    point = {
        "job": "peg",
        "index": 1,
        "scene": 12,
        "lift_step": 32,
        "position": {"x_mm": -50.12, "half_mm": 109.0},
    }
    rendered = paired_view._trial(trial, None, point)
    assert rendered["lift"] == {"step": 32, "x_mm": -50.12, "half_mm": 109.0}
    assert "mm" not in rendered and "camera" not in rendered
    assert "lift" not in paired_view._trial(trial, None)
    with pytest.raises(ValueError, match="coverage"):
        paired_view.render(tmp_path / "view.html", {}, [], [], {"observations": []}, lifts=[point])


@pytest.mark.parametrize("flag", ["--grips", "--check-grips"])
def test_secondary_replay_needs_original_reference(flag, tmp_path, monkeypatch):
    import sys

    from report import mechanism

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mechanism",
            "replay",
            "cohort",
            "journal",
            "design",
            "prediction",
            flag,
            str(tmp_path / "planned"),
        ],
    )
    with pytest.raises(SystemExit) as exc:
        mechanism.main()
    assert exc.value.code == 2


def test_public_prompts_and_motion_are_separate_and_no_reject_vanishes():
    import csv

    from report import autonomous

    directory = autonomous.DATA / "grips"

    def read(name):
        with (directory / (name + ".csv")).open() as stream:
            return list(csv.DictReader(stream))

    evidence = read("evidence")
    trials = read("trials")
    programs = read("programs")
    assert len(evidence) == 144 and len(trials) == 720 and len(programs) == 90
    assert {int(t["search_scene"]) for t in evidence} == {0, 1, 2, 3, 17, 23, 42, 43}
    assert {int(t["scene"]) for t in trials} == {12, 13, 14, 15, 60, 61, 62, 63}
    voted = [t for t in evidence if t["flagged"] == "1" and t["reachable_mm"]]
    assert len(voted) == 20
    assert all(
        t["check"] == "redirect" and t["offsets_mm"].split()[2] == t["reachable_mm"] for t in voted
    )
    offsets = [int(t["reachable_mm"]) for t in voted]
    assert (min(offsets), max(offsets)) == (-80, -75)
    for t in trials:
        if t["status"] == "invalid":
            assert not t["lift_step"] and not t["x_mm"]
        else:
            assert 0 < int(t["lift_step"]) <= 100
            assert float(t["fraction"]) == float(t["x_mm"]) / float(t["half_mm"])
            assert grips.region(float(t["fraction"])) == t["region"]
    assert sum(bool(t["lift_step"]) for t in trials) == 648
    assert sum(t["outcome"] == "policy_error" and bool(t["lift_step"]) for t in trials) == 2
    for p in programs:
        rows = [t for t in trials if t["job"] == p["job"] and t["index"] == p["index"]]
        assert len(rows) == 8
        xs = [float(t["fraction"]) for t in rows if t["lift_step"]]
        assert len(xs) == int(p["lifts"])
        if xs:
            assert float(p["fraction"]) == pytest.approx(np.median(xs))
        assert int(p["camera_added"]) == sum(
            t["camera_contact"] == "1" and t["original_contact"] == "0" for t in rows
        )

    # A proposal on eight layouts counts once in the direction comparison.
    flagged = [p for p in programs if p["flagged"] == "1" and p["phase"] == "grasp"]
    assert len(flagged) == 8
    for area, proposals, layouts in (("white", 1, 5), ("middle", 2, 19), ("orange", 5, 40)):
        assert sum(p["region"] == area for p in flagged) == proposals
        assert sum(int(p[area]) for p in flagged) == layouts
    assert (
        min(float(t["fraction"]) for t in trials if t["flagged"] == "1" and t["lift_step"]) > -0.75
    )
    for phase, flag, expected, identical in (
        ("grasp", "1", 64, 0),
        ("grasp", "0", 168, 64),
        ("place", "1", 56, 56),
        ("place", "0", 216, 216),
    ):
        subset = [p for p in programs if p["flagged"] == flag and p["phase"] == phase]
        assert sum(int(p["prefix_pairs"]) for p in subset) == expected
        assert sum(int(p["same_through_lift"]) for p in subset) == identical
