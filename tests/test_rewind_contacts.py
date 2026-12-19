"""Checks for the descriptive contact record. Controller inputs stay unchanged."""

import math

import pytest

from rewind import contacts


def measurement(camera, peg=None):
    if peg is None:
        peg = [0.0] * len(camera)
    case = {"group": "new", "parent": 3, "scene": 90, "trigger": 2, "steps": len(camera), "win": 0}
    return contacts.measurements(
        case, [-109, [0, 0, 0], [1, 0, 2]], list(zip(camera, peg, strict=True))
    )


def test_sampling_excludes_warning_and_uses_measured_tip():
    a = measurement([0, 70, 0, 0, 0, 0, 0])
    assert a["projection_mm"] == 110 and a["camera_at_warning_n"] == 70
    assert a["camera_first_above_1n"] is None and a["camera_peak_n"] == 0
    assert measurement([0, 30, 2, 2, 2, 2])["camera_final_5_above_1n"] == 0


def test_strict_thresholds_and_final_five():
    a = measurement([0, 0, 0, 10, 4, 1, 8, 2], [4] * 8)
    assert a["camera_first_above_1n"] == 4 and a["camera_final_5_above_0n"] == 1
    assert not a["camera_final_5_above_1n"]
    b = measurement([0, 0, 0, 15, 20, 15, 20, 15], [2] * 8)
    c = measurement([0, 0, 0, 20, 20, 20, 20, 0])
    result = contacts.counts([a, b, {**c, "win": 1}])["new"]
    assert result["miss"]["camera_any"] == 2 and result["miss"]["camera_final"] == 1
    assert result["miss"]["camera_and_peg_final"] == 1
    assert result["miss"]["camera_final_above_10n"] == 1
    assert result["win"]["camera_any"] == 1 and result["win"]["camera_final"] == 0
    for invalid in [math.inf, math.nan, -1]:
        with pytest.raises(ValueError, match="contact samples"):
            measurement([0, 0, invalid])


def test_illustration_uses_recorded_order_with_two_alerts_and_different_outcomes():
    cases = [{"parent": 14, "scene": 2, "win": 0}]
    for s, win in [(10, 0), (8, 1), (3, 1)]:
        cases.extend([{"parent": 14, "scene": s, "win": 0}, {"parent": 15, "scene": s, "win": win}])
    assert contacts.shared_case(cases, [2, 10, 8, 3]) == 8
    with pytest.raises(ValueError, match="no discordant"):
        contacts.shared_case(cases, [2, 10])
