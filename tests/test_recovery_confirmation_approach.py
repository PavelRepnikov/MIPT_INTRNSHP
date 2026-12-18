import math

import pytest

from recovery import geometry
from recovery.confirmation import approach, positions


def sample(points, *, entered=None, outcome="truncated"):
    row = {
        "index": "1",
        "scene": "41",
        "record": "hash",
        "outcome": outcome,
        "role": "subset",
        "estimates": "square",
        "before": "policy_error",
        "steps": str(len(points)),
        "prefix": "m",
        "motion": "m",
    }
    trace = {
        "xyz_m": points,
        "entered": entered,
        "radius": 0.02,
        "half": 0.1,
        "original": "hash",
    }
    return row, trace


def test_first_closest_step_and_separate_alignment_are_checked():
    points = [(-0.2, 0, 0), (-0.018, 0.024, -0.02), (-0.018, 0.024, -0.02), (0, 0.1, 0)]
    source, trace = sample(points)
    row = approach.measure(source, trace)
    assert row["separate"] == 1
    assert row["nearest_step"] == 2
    assert row["nearest_mm"] == 5
    assert (row["depth_mm"], row["lateral_mm"], row["vertical_mm"]) == (3, 4, 0)
    assert row["entered"] is None
    other, _ = geometry.measurement(source["outcome"], {}, 4, trace)
    assert other["nearest_mm"] == pytest.approx(row["nearest_mm"])
    assert other["nearest_step"] == row["nearest_step"]
    assert approach.describe([row])["miss_median_mm"] == 5


def test_success_checks_the_first_command_and_excludes_wins_from_miss_gaps():
    points = [(-0.1, 0, 0), (-0.015, 0.02, -0.02)]
    source, trace = sample(points, entered=1, outcome="success")
    row = approach.measure(source, trace)
    assert row["nearest_mm"] == 0
    assert (row["entered"], row["nearest_step"], row["separate"]) == (1, 2, 0)
    assert approach.describe([row])["miss_median_mm"] is None
    with pytest.raises(ValueError, match="aperture entry"):
        approach.measure(source, {**trace, "entered": 2})
    with pytest.raises(ValueError, match="insertion command"):
        approach.measure({**source, "outcome": "truncated"}, trace)
    with pytest.raises(ValueError, match="insertion command"):
        approach.measure(*sample(points + points[-1:], entered=1, outcome="success"))
    with pytest.raises(ValueError, match="finite"):
        approach.measure(*sample([(0, math.nan, 0)]))


def test_approach_checks_prefix_and_dimensions_and_original_enrollment():
    original = [(-0.12, -0.05, 0)]
    records, traces = {}, {}
    for role in approach.ROLES:
        key = "0001-" + role
        row, trace = (
            sample(original, outcome="policy_error")
            if role == "parent"
            else sample(original + [(-0.09, 0, 0)], entered=2)
        )
        records[key] = {**row, "role": role}
        traces[key] = trace
    rows, totals = approach.derive(records, traces)
    assert len(rows) == totals["recordings"] == 4
    assert totals["groups"]["faults_square"]["subset"]["entered"] == 1
    assert totals["groups"]["faults_neither"]["parent"]["starts"] == 0
    with pytest.raises(ValueError, match="coverage"):
        approach.derive(records, dict(list(traces.items())[:3]))
    with pytest.raises(ValueError, match="fixed object"):
        approach.derive(records, {**traces, "0001-subset": {**traces["0001-subset"], "half": 0.2}})
    traces["0001-subset"]["xyz_m"][0] = (-0.22, -0.05, 0)
    with pytest.raises(ValueError, match="continued physical prefix"):
        approach.derive(records, traces)


def test_select_only_by_original_before_observing_the_distances():
    selected = approach.select()
    assert len(selected) == 4 * (15 + 296)
    for role in approach.ROLES:
        assert sum(r["role"] == role and r["before"] == "success" for r in selected.values()) == 15
        assert (
            sum(r["role"] == role and r["before"] == "policy_error" for r in selected.values())
            == 296
        )
    assert not any(r["before"] == "truncated" for r in selected.values())
    assert {"0754-subset", "1002-subset", "1737-subset"} <= selected.keys()


def test_existing_measurement_directory_is_never_overwritten(tmp_path):
    with pytest.raises(FileExistsError):
        positions.build(None, output=tmp_path)
