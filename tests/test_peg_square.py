"""Known square centers with foreground occlusion and projective sampling."""

import csv
import json
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import peg_reobserve as panel
from evaluator.vision import peg
from report import occlusions
from search import logs, program


def camera_view(radius, center, visible):
    # The fixture occupies the x=0 plane. Optical z points along world x,
    # image right is -y, image down is -z. Pixel centers land 3 mm apart.
    ext = np.array([[0, -1.0, 0, 0], [0, 0, -1, 0.1], [1, 0, 0, 0.9]])
    intrinsic = np.array([[300.0, 0, 128], [0, 300.0, 128], [0, 0, 1.0]])
    v, u = np.indices((256, 256)) + 0.5
    x = -(u - 128) * 0.003
    z = 0.1 - (v - 128) * 0.003
    side = radius + 0.003
    inside = (abs(x - center[0]) < side) & (abs(z - center[1]) < side)
    front = z > (center[1] + (visible * 2 - 1) * side)
    depth = np.where(front, 0.62, np.where(inside, 0.95, 0.9))
    return SimpleNamespace(extrinsic_cv=ext, intrinsic_cv=intrinsic, depth_m=depth)


@pytest.mark.parametrize("radius", [0.016, 0.020, 0.024])
@pytest.mark.parametrize("center", [(-0.0271, 0.0952), (0.0083, 0.1159), (0.031, 0.131)])
@pytest.mark.parametrize("visible", [0.45, 0.72])
def test_half_hidden_square_in_calibrated_depth(radius, center, visible):
    camera = camera_view(radius, center, visible)
    obs = SimpleNamespace(cameras={"base_camera": camera})
    half = [0.11, radius, radius]
    assert peg.opening(obs, np.eye(4), half) is None
    target = peg.opening(obs, np.eye(4), half, square=True)
    assert target is not None
    np.testing.assert_allclose(target[:3, 3], [0, *center], atol=0.00151)
    np.testing.assert_array_equal(target[:3, :3], np.eye(3))


def test_square_requires_consistent_dimensions_and_support():
    center = [0.023, 0.12]
    camera = camera_view(0.020, center, 0.55)
    hole, face = peg._opening_points(camera, np.zeros(3), np.eye(3), 0.11)
    assert peg._square(hole, face, 0.020) is not None
    assert peg._square(hole[:9], face, 0.020) is None
    assert peg._square(hole, face, 0.013) is None
    assert peg._square(hole, face, 0.030) is None
    assert peg._square(hole, face[face[:, 1] > 0.10], 0.020) is None
    assert peg._square(hole, face[face[:, 1] < 0.10], 0.020) is None
    assert peg._square(hole, np.vstack([face, center]), 0.020) is None


def test_one_upright_can_be_occluded():
    center = [-0.0105, 0.12]
    camera = camera_view(0.018, center, 0.56)
    hole, face = peg._opening_points(camera, np.zeros(3), np.eye(3), 0.11)
    for sign in (-1, 1):
        points = face[sign * (face[:, 0] - center[0]) < 0.020]
        fit = peg._square(hole, points, 0.018)
        assert fit is not None
        np.testing.assert_allclose(fit, center, atol=0.00151)


def test_only_perception_changes_in_the_square_comparison():
    before = json.loads(panel.DESIGN.read_text())
    design = json.loads(panel.SQUARE_DESIGN.read_text())
    sources = panel.prepare(design, square=True)
    assert before["programs"]["original"] == design["programs"]["original"]
    assert before["development_scenes"] == design["development_scenes"]
    assert before["episode_cap"] == design["episode_cap"] == 224
    assert sources["retry"].replace(panel.SQUARE.encode(), b"") == sources["original"]
    assert program.validate(
        program.definitions(sources["retry"]).decode(),
        anchor=sources["original"],
        allowed="perceive",
    ).changed == ["perceive"]
    with pytest.raises(ValueError, match="comparison changed"):
        panel.prepare(design)


def test_published_camera_fields_reproduce_the_estimates():
    cases = occlusions.diagnose(occlusions.read())
    assert sorted(cases) == sorted([*panel.MISSING, 117, 118])
    assert [s for s, d in cases.items() if d["center_mm"] is None] == [37, 75, 80, 88, 111]
    assert max(d["upper_support"] for d in cases.values()) == 1
    assert cases[20] == {"through_rays": 133, "upper_support": 0, "center_mm": [34.47, 136.37]}


def test_camera_archive_rejects_unexpected_fields_and_duplicate_ids(tmp_path):
    with np.load(occlusions.ARCHIVE, allow_pickle=False) as archive:
        arrays = dict(archive)
    path = tmp_path / "data.npz"
    np.savez(path, **arrays, extra=np.zeros(1))
    with pytest.raises(ValueError, match="fields"):
        occlusions.read(path)
    arrays["scenes"][1] = arrays["scenes"][0]
    np.savez(path, **arrays)
    with pytest.raises(ValueError, match="layouts"):
        occlusions.read(path)


def test_reject_altered_control_or_inferred_target(tmp_path, monkeypatch):
    results = panel.RESULTS
    (tmp_path / "peg-reobserve.json").symlink_to(results / "peg-reobserve.json")
    monkeypatch.setattr(occlusions, "DATA", tmp_path)
    path = tmp_path / "peg-square.json"
    for field, value, message in (
        ("reset", "changed", "Different control"),
        ("inferred", False, "Different estimate"),
    ):
        data = logs.read(results / path.name)
        row = next(r for r in data["pairs"] if r["scene"] == 20)
        row[field] = value
        logs.write(path, data)
        with pytest.raises(ValueError, match=message):
            occlusions.verify()


def test_published_lower_edge_results():
    assert occlusions.verify() == {
        "layouts": 112,
        "missing": 17,
        "inferred": 12,
        "solved_with_estimate": 10,
        "wins": [20, 29, 31, 66, 81, 92, 93, 95, 103, 117],
        "losses": [],
        "both": 83,
        "neither": 19,
        "difference": 10 / 112,
    }
    panel_data = logs.read(panel.RESULTS / "peg-square.json")
    rows = panel_data["pairs"]
    assert sum(r["states"][0] == r["states"][1] for r in rows) == 100
    assert all(r["first_changed_tick"] == 46 for r in rows if r["inferred"])
    assert [r["scene"] for r in rows if r["inferred"] and not r["retry"]] == [70, 118]


def test_milestones_match_both_policies_and_reported_failure_counts():
    pairs = logs.read(panel.RESULTS / "peg-square.json")["pairs"]
    with (panel.RESULTS / "peg-square-events.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    failures = Counter()
    assert len(rows) == 2 * len(pairs)
    for i, row in enumerate(rows):
        pair = pairs[i // 2]
        name = ("original", "retry")[i % 2]
        assert int(row["scene"]) == pair["scene"] and row["controller"] == name
        assert int(row["steps"]) == pair["steps"][i % 2]
        assert (row["outcome"] == "success") == pair[name]
        assert 0 < int(row["grasped"]) <= int(row["lifted"]) <= int(row["steps"])
        if row["entered"]:
            assert int(row["lifted"]) <= int(row["entered"]) <= int(row["steps"])
        target = "initial" if pair["group"] == "initial_target" else "missing"
        assert row["target"] == ("inferred" if name == "retry" and pair["inferred"] else target)
        if name == "retry" and not pair[name]:
            failures[row["target"], bool(row["entered"])] += 1
    assert failures == {
        ("initial", True): 8,
        ("initial", False): 4,
        ("inferred", False): 2,
        ("missing", False): 5,
    }
