"""Known square centers with foreground occlusion and projective sampling."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import peg_reobserve as panel
from evaluator.vision import peg
from search import program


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
