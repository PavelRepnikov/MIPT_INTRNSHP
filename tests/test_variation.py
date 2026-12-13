"""Local variation is a fixed-parent diagnostic, including when exported and replayed."""

import csv
import json
import xml.etree.ElementTree as ET
from importlib.metadata import distribution
from pathlib import Path

import numpy as np
import pytest

from benchmarks import deepseek
from evaluator import sandbox
from evaluator import simulator as sim
from evaluator.vision.geometry import pose, turn
from experiments import analysis, comparison, config, records, report, runner
from search import logs, program, variation
from search.repair import clearance
from search.repair.geometry import box
from tests.test_search import mock_search

DESIGN = Path(config.__file__).parent / "configs" / "peg-attachment.json"


def test_attachment_grid_and_unchanged_control():
    plan, tapes = config.read(DESIGN)
    assert not plan.live and not plan.recorded and not tapes
    assert plan.budget["episode_slots"] == {"search": 128, "validation": 24, "research": 32}
    assert plan.budget["live_calls"] == plan.budget["completion_tokens"] == 0
    assert plan.budget["episodes"] == 184
    parent = program.validate(variation.original())
    assert sandbox.identifier(parent.source) == variation.PARENT
    unique = set()
    for slot in range(1, 9):
        a, first = variation.proposal("postlift", slot)
        b, second = variation.proposal("closure", slot)
        assert a["body"] == {**b["body"], "measurement": "postlift"}
        assert first["input_tokens"] == first["output_tokens"] == 0
        baseline = program.validate(first["source"])
        closure = program.validate(second["source"], anchor=baseline.source, allowed="grasp")
        assert closure.changed == ["grasp"]
        assert closure.source.index(b"mem['closure_pose'] =") < closure.source.index(b"tool_now =")
        if slot == 1:
            assert parent.source == baseline.source
            assert program.validate(first["source"], anchor=parent.source).changed == []
        unique.update((baseline.identity, closure.identity))
    assert len(unique) == 16


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "live"},
        {"methods": ["phase"]},
        {"methods": ["closure", "postlift", "phase"]},
        {"seeds": [202601, 202602]},
        {"slots": 7, "checkpoints": [7]},
        {"founders": 2},
        {"baseline": "closure"},
        {"tasks": {sim.TOOLHANG: {"search": [0], "validation": [1], "research": [2]}}},
    ],
)
def test_local_sweep_is_a_single_registered_parent(change):
    with pytest.raises(ValueError):
        config.build({**json.loads(DESIGN.read_text()), **change})


def test_local_parent_pinned_before_run(monkeypatch, tmp_path):
    changed = logs.read(variation.TRANSCRIPT)
    changed["turns"][2]["generation"]["source"] += "\n# changed"
    path = tmp_path / "source.json"
    logs.write(path, changed)
    monkeypatch.setattr(variation, "TRANSCRIPT", path)
    with pytest.raises(ValueError, match="parent changed"):
        runner.start(DESIGN, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_pair_counts_are_by_both_scene_and_variant():
    def job(name, x, y):
        return {
            "method": name,
            "variants": [
                {"slot": 1, "episodes": 3, "solved": x},
                {"slot": 2, "episodes": 3, "solved": y},
            ],
        }

    assert analysis._sweep([job("closure", [3], [1, 2]), job("postlift", [1], [1])]) == {
        "pairs": 6,
        "wins": 2,
        "losses": 1,
        "both": 1,
        "neither": 2,
        "closure": 3,
        "postlift": 2,
        "difference": 1 / 6,
    }


def test_same_input_to_each_insertion_choice():
    plan, tapes = config.read(DESIGN.with_name("peg-insertion.json"))
    assert plan.budget["episodes"] == 184 and not tapes
    _, parent = variation.proposal("closure", 8)
    assert variation.proposal("direct", 1)[1]["source"] == parent["source"]
    unique = set()
    for slot in range(1, 9):
        a, first = variation.proposal("direct", slot)
        b, second = variation.proposal("ramp", slot)
        assert b["body"] == {**a["body"], "approach": "ramp"}
        baseline = program.validate(first["source"])
        changed = program.validate(second["source"], anchor=baseline.source, allowed="place")
        assert changed.changed == ["place"]
        unique.update((baseline.identity, changed.identity))
    assert len(unique) == 16
    with pytest.raises(ValueError):
        config.build({**plan.spec, "methods": ["direct", "closure"]})


def test_camera_projection_and_missing_clearance():
    urdf = distribution("mani-skill").locate_file("mani_skill/assets/robots/panda/panda_v3.urdf")
    tree = ET.parse(urdf)

    def frame(name):
        x = tree.find(name + "/origin")
        xyz = np.fromstring(x.attrib["xyz"], sep=" ")
        a, b, c = np.fromstring(x.attrib["rpy"], sep=" ")
        return pose(xyz, turn(c, 2) @ turn(b, 1) @ turn(a, 0))

    collision = "./link[@name='camera_link']/collision"
    actual = clearance.camera_housing()
    expected = (
        np.linalg.inv(frame("./joint[@name='panda_hand_tcp_joint']"))
        @ frame("./joint[@name='realsense_joint']")
        @ frame("./joint[@name='camera_link_joint']")
        @ frame(collision)
    )
    assert np.allclose(expected, actual.transform)
    full = np.fromstring(tree.find(collision + "/geometry/box").attrib["size"], sep=" ")
    assert np.allclose(2 * actual.half, full)
    assert clearance.camera_offset() == 0.066
    fixture = [box([0.1, 0, -0.08], [0.1, 0.12, 0.12])]
    old = pose([-0.03, 0, 0])
    new = pose([-clearance.camera_offset(), 0, 0])
    assert clearance.separation(old, clearance.fingers(0.04), fixture) > 0
    assert clearance.separation(old, [actual], fixture) < 0
    assert clearance.separation(new, [actual], fixture) > clearance.MARGIN


def test_housing_arms_change_only_grasp_and_keep_reference():
    plan, _ = config.read(DESIGN.with_name("peg-housing.json"))
    assert plan.budget["episodes"] == 184
    assert variation.proposal("fixed", 1)[1]["source"] == variation.proposal("ramp", 2)[1]["source"]
    unique = set()
    for slot in range(1, 9):
        left, first = variation.proposal("fixed", slot)
        right, second = variation.proposal("housing", slot)
        assert left["body"] == {**right["body"], "grip_rule": "fixed"}
        start = program.validate(first["source"])
        change = program.validate(second["source"], anchor=start.source, allowed="grasp")
        assert change.changed == ["grasp"]
        assert ("robot.track_peg(" in second["source"]) == left["body"]["refit"]
        unique.update((start.identity, change.identity))
    assert len(unique) == 16


@pytest.mark.parametrize("file", ["peg-attachment.json", "peg-insertion.json", "peg-housing.json"])
def test_local_pause_export_and_exact_replay_without_provider(monkeypatch, tmp_path, file):
    mock_search(monkeypatch)

    def forbid(*args):
        pytest.fail("A local run attempted to access the provider")

    monkeypatch.setattr(deepseek, "token", forbid)
    monkeypatch.setattr(deepseek, "complete", forbid)
    spec = json.loads(DESIGN.with_name(file).read_text())
    spec.update(
        tasks={sim.PEG: {"search": [0], "validation": [1], "research": [2]}}, checkpoints=[8]
    )
    path = tmp_path / "sweep.json"
    path.write_text(json.dumps(spec))
    root = tmp_path / "local"
    with pytest.raises(ValueError, match="--live"):
        runner.start(path, root, live=True)
    _, paused = runner.start(path, root, stop_after=3)
    assert paused is None
    result = runner.advance(root)
    manifest, verified = records.results(root)
    assert result == verified and manifest["parent"] == variation.PARENT
    assert result["sweep"]["pairs"] == result["sweep"]["neither"] == 8
    for field in ("live_calls", "input_tokens", "output_tokens", "invalid", "interrupted"):
        assert not result["usage"][field]
    assert result["usage"]["search_calls"] == 16
    assert "Paired search outcomes" in report.render(root).read_text()
    assert len(list(csv.DictReader((root / "variants.csv").read_text().splitlines()))) == 16
    assert "Variant number" in (root / f"{sim.PEG}.svg").read_text()
    other, repeated = runner.start(root / "replay.json", tmp_path / "copy")
    assert repeated["outcomes"] == result["outcomes"] and repeated["sweep"] == result["sweep"]
    assert all(r["same_founders"] for r in comparison.compare(root, other)["rows"])
    design, tapes = config.read(root / "replay.json")
    tapes[design.jobs[0].key]["turns"][0]["generation"]["source"] = "different"
    with pytest.raises(ValueError, match="fixed grid"):
        config.check_tapes(design, tapes)
