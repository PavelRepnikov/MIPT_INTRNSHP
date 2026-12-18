from types import SimpleNamespace

import pytest

from recovery import geometry as g


def measurement(points, outcome="truncated", entry=None):
    info = {"entered": entry} if entry else {}
    trace = {"radius": 0.02, "half": 0.1, "xyz_m": points}
    return g.measurement(outcome, info, len(points), trace)


def test_separate_native_conditions_and_first_minimum():
    points = [
        [-0.12, 0.01, 0.01],
        [-0.08, 0.02, 0],
        [-0.03, 0.01, 0],
        [0.01, 0.04, 0.01],
        [-0.03, 0.01, 0],
    ]
    r, _ = measurement(points, entry=2)
    assert r["any_depth"] == r["any_transverse"] == r["separate"] == 1
    assert r["nearest_step"] == 3 and r["nearest_mm"] == pytest.approx(15)
    assert r["aligned_gap_mm"] == pytest.approx(15)
    assert r["terminal_mm"] == pytest.approx(15)
    # A smaller residual off to the side can coexist with a large aligned shortfall.
    r, _ = measurement(points + [[0.012, 0.021, 0]], entry=2)
    assert r["nearest_mm"] == pytest.approx(1)
    assert r["aligned_gap_mm"] == pytest.approx(15)


def test_win_must_coincide_with_final_step_and_aperture():
    pts = [[-0.015, 0.02, -0.02]]
    r, _ = measurement(pts, "success", 1)
    assert r["nearest_mm"] == r["aligned_gap_mm"] == 0 and not r["separate"]
    with pytest.raises(ValueError, match="success time"):
        measurement(pts, "truncated", 1)
    with pytest.raises(ValueError, match="success time"):
        measurement(pts * 2, "success", 1)
    with pytest.raises(ValueError, match="aperture"):
        measurement(pts, "success")
    with pytest.raises(ValueError, match="measurement"):
        measurement([[float("nan"), 0, 0]])


def test_empty_original_has_no_approach_comparison():
    empty, _ = measurement([], "policy_error")
    motion, distances = measurement([[-0.12, 0.05, 0]])
    row = g.paired(
        "p",
        "c",
        {"p": empty, "c": motion},
        {"c": distances},
        {"continuation": 0, "suffix_arm_steps": None},
        "cleared",
    )
    assert row["matched_nearest_mm"] is None and empty["nearest_mm"] is None
    assert g.compare([row], "nearest_mm")["pairs"] == 0
    assert g.summary([{**row, "slot": 17}])["zero_parent_actions"] == 1


def test_a_longer_attempt_can_get_closer_without_changing_the_prefix():
    old, after = [[-0.12, 0.05, 0]], [[-0.06, 0.02, 0.02]]
    parent, _ = measurement(old, "policy_error")
    child, distances = measurement(old + after, entry=2)
    row = g.paired(
        "p",
        "c",
        {"p": parent, "c": child},
        {"c": distances},
        {"continuation": 1, "suffix_arm_steps": 1},
        "cleared",
    )
    result = g.summary([{**row, "slot": 3}])
    assert result["complete"]["closer"] == 1 and result["matched"]["tied"] == 1
    assert result["entered"] == result["entered_programs"] == 1
    with pytest.raises(ValueError, match="prefix"):
        g.paired(
            "p",
            "c",
            {"p": parent, "c": child},
            {"c": distances[::-1]},
            {"continuation": 1, "suffix_arm_steps": 1},
            "cleared",
        )


def test_geometry_catalogue_deduplicates_anchors_and_keeps_rejected_wins():
    study = SimpleNamespace(
        pairs={89: {}},
        scenes=[11, 12, 13],
        assessment={
            (89, "parent"): ["policy_error", "truncated", "success"],
            (89, "masked"): ["truncated", "success", "success"],
            (89, "usual"): ["truncated", "truncated", "truncated"],
            (89, "context"): ["success", "truncated", "truncated"],
        },
        gates={89: {"masked": "no_reduction", "usual": "adopt", "context": "adopt"}},
        rows={(89, k): {"policy": k} for k in ("parent", "masked", "usual", "context")},
    )
    cases, links = g.catalogue(study)
    assert len(cases) == 7
    assert len(links) == 4
    assert sum(kind == "cleared" for _, _, kind in links) == 2
    assert "0089-masked-11" not in cases and "0089-masked-12" in cases
