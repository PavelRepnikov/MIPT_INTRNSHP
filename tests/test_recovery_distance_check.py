import pytest

from recovery import distance_check as check


def test_independent_measurement_and_exact_success_timing():
    packet = {"radius": 0.02, "half": 0.06, "xyz_m": [[-0.025, 0, 0], [0, 0.02, 0.001]]}
    row = {
        "steps": "2",
        "outcome": "success",
        "entered": "1",
        "any_depth": "1",
        "any_transverse": "1",
        "separate": "0",
        "aligned_gap_mm": "0",
        "nearest_mm": "0",
        "nearest_step": "2",
        "terminal_mm": "0",
    }
    assert check.measure(row, packet) == pytest.approx([10, 0])
    with pytest.raises(ValueError, match="insertion command"):
        check.measure({**row, "outcome": "truncated"}, packet)
    with pytest.raises(ValueError, match="aperture command"):
        check.measure({**row, "entered": "2"}, packet)
    with pytest.raises(ValueError, match="terminal"):
        check.measure({**row, "terminal_mm": "1"}, packet)


def test_separated_depth_and_alignment_do_not_make_a_win():
    packet = {"radius": 0.02, "half": 0.06, "xyz_m": [[-0.035, 0, 0], [0, 0.023, 0.024]]}
    row = {
        "steps": "2",
        "outcome": "truncated",
        "entered": "1",
        "any_depth": "1",
        "any_transverse": "1",
        "separate": "1",
        "aligned_gap_mm": "20",
        "nearest_mm": "5",
        "nearest_step": "2",
        "terminal_mm": "5",
    }
    assert check.measure(row, packet) == pytest.approx([20, 5])
    with pytest.raises(ValueError, match="separate criteria"):
        check.measure({**row, "separate": "0"}, packet)


def test_unissued_command_prefix_excluded_and_small_changes_visible():
    a = {
        "entered": "",
        "parent_nearest_mm": "43",
        "matched_nearest_mm": "43",
        "nearest_mm": "42.99",
    }
    b = {**a, "parent_nearest_mm": "", "matched_nearest_mm": ""}
    c = {**a, "nearest_mm": "30", "matched_nearest_mm": "51"}
    out = check.details([a, b, c])
    assert out["matched"]["farther"] == out["matched"]["tied"] == 1
    assert out["complete"]["closer"] == 2
    assert out["complete"]["over_1_mm"] == out["complete"]["over_10_mm"] == 1
