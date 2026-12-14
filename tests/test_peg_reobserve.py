"""An extra observation reuses the public sensor geometry without moving the arm."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import peg_reobserve as panel
from evaluator import robot, sandbox
from evaluator.vision import peg
from report import opening
from search import logs, program


def test_measures_current_depth_with_original_pose(monkeypatch):
    camera = object()
    obs = SimpleNamespace(cameras={"base_camera": camera})
    face = peg.pose([0.03, 0.12, 0], peg.turn(1.45))
    half = np.array([0.11, 0.02, 0.02])
    offsets = np.array([0.008, 0.13])
    count = 0

    def detect(frame, position, orientation, length, radius):
        nonlocal count
        count += 1
        assert frame is camera and (length, radius) == tuple(half[:2])
        np.testing.assert_array_equal(position, face[:3, 3])
        np.testing.assert_array_equal(orientation, face[:3, :3])
        return offsets if count == 1 else None

    monkeypatch.setattr(peg, "_opening", detect)
    target = robot.Panda.peg_opening(obs, face, half)
    np.testing.assert_allclose(target[:3, 3], face[:3, 3] + face[:3, 1:3] @ offsets)
    np.testing.assert_array_equal(target[:3, :3], face[:3, :3])
    assert robot.Panda.peg_opening(obs, face, half) is None
    assert robot.Panda.peg_opening(obs, None, half) is None
    assert robot.Panda.peg_opening(obs, face, None) is None
    for bad in ([0.1, 0.02], [0.1, 0, 0.02], [np.nan, 1, 1]):
        with pytest.raises(ValueError, match="finite"):
            robot.Panda.peg_opening(obs, face, bad)
    assert count == 2


def test_frozen_sources_and_charge():
    spec = json.loads(panel.DESIGN.read_text())
    sources = panel.prepare(spec)
    assert len(panel.SCENES) == 112 and spec["episode_cap"] == 224
    assert set(panel.MISSING) <= set(panel.SCENES)
    assert not panel.SKIP.intersection(panel.SCENES)
    assert all(0 <= s < 128 for s in panel.SCENES)
    for name, src in sources.items():
        assert sandbox.identifier(src) == spec["programs"][name]
    assert sources["retry"].replace(panel.INSERT.encode(), b"") == sources["original"]
    assert program.validate(
        program.definitions(sources["retry"]).decode(),
        anchor=sources["original"],
        allowed="transport",
    ).changed == ["transport"]
    for field, value in [
        ("episode_cap", 225),
        ("model_calls", 1),
        ("programs", {}),
        ("development_scenes", [*panel.SCENES[:-1], 128]),
    ]:
        with pytest.raises(ValueError, match="comparison changed"):
            panel.prepare({**spec, field: value})


def test_gain_loss_contrasts_include_unchanged_failures():
    observed = panel.contrasts({"original": {"solved": [1, 2]}, "retry": {"solved": [0, 1, 3]}})
    assert observed == {
        "wins": [0, 3],
        "losses": [2],
        "both": 1,
        "neither": 108,
        "difference": 1 / 112,
    }


def test_published_camera_comparison():
    complete = logs.read(panel.RESULTS / "peg-reobserve.json")
    primary = logs.read(panel.RESULTS / "peg-reobserve-observed.json")
    assert complete["contrasts"]["wins"] == [81]
    assert complete["contrasts"]["losses"] == []
    assert primary["incomplete"]["as_failure"]["wins"] == [81]
    assert primary["incomplete"]["as_success"]["wins"] == [81, 92]
    pairs = {row["scene"]: row for row in complete["pairs"]}
    assert list(pairs) == panel.SCENES
    assert [s for s, r in pairs.items() if r["group"] == "inspected_missing"] == panel.MISSING
    assert [s for s, r in pairs.items() if r["group"] == "other_missing"] == [117, 118]
    assert not pairs[20]["original"] and not pairs[20]["retry"]
    for scene, row in pairs.items():
        if scene in (81, 118):
            assert row["first_changed_tick"] == 46
            assert row["actions"][0] != row["actions"][1]
        else:
            assert row["first_changed_tick"] is None
            assert row["actions"][0] == row["actions"][1]
            assert row["states"][0] == row["states"][1]


def test_opening_audit_rejects_replaced_or_recounted_observations():
    full = logs.read(panel.RESULTS / "peg-reobserve.json")
    primary = logs.read(panel.RESULTS / "peg-reobserve-observed.json")
    primary["incomplete"]["as_failure"]["wins"].append(92)
    with pytest.raises(ValueError, match="bounds"):
        opening.observed(primary, full)
    primary = logs.read(panel.RESULTS / "peg-reobserve-observed.json")
    primary["cells"]["retry"]["solved"].append(92)
    with pytest.raises(ValueError, match="score"):
        opening.observed(primary, full)
