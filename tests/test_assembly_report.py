"""Private D2 geometry checks for the archived partial placements."""

from types import SimpleNamespace

import numpy as np
import pytest

from report import assembly


def test_aligned_insert_has_six_mm_lateral_and_four_mm_top_margin():
    center = np.array([-0.31, 0.09, 0.819])
    insert = center + [0, 0, 0.032]
    expected = {
        "center_xy_mm": 0,
        "side_margin_mm": 6,
        "bottom_above_rim_mm": -38,
        "top_above_rim_mm": -4,
    }
    assert assembly.measure(center, insert, np.eye(3), np.eye(3)) == expected
    yaw = np.array([[0.6, 0.8, 0], [-0.8, 0.6, 0], [0, 0, 1]])
    assert assembly.measure(center, insert, yaw, yaw) == expected
    turned = assembly.measure(center, insert, np.eye(3), yaw)
    assert turned["center_xy_mm"] == 0 and turned["side_margin_mm"] == pytest.approx(-14.4)
    hovering = assembly.measure(center, insert + [0, 0.015, 0.04], np.eye(3), np.eye(3))
    assert hovering["center_xy_mm"] == 15 and hovering["side_margin_mm"] == -9
    assert hovering["bottom_above_rim_mm"] == 2


def test_d2_case_binding_includes_temporary_stages(tmp_path, monkeypatch):
    fields = {"search": 801, "panel": "validation", "checkpoint": 6, "slot": 5, "scene": 5}
    episode = SimpleNamespace(
        actions=[1, 2, 3, 4],
        state_hashes=list("rabcd"),
        milestones={"first_piece_assembled": 2, "lost_insert": 4},
    )
    monkeypatch.setattr(assembly, "_cases", lambda _: [(fields, episode, None)])
    rows = [
        {
            **assembly._identity(fields, episode, i),
            "native_first": int(1 < i < 4),
            "center_xy_mm": 7,
            "side_margin_mm": 5,
            "bottom_above_rim_mm": -38,
            "top_above_rim_mm": -4 if i == 3 else 3,
        }
        for i in range(1, 5)
    ]
    good = tmp_path / "trace.csv"
    assembly.save(good, rows)
    assert assembly.verify(tmp_path, good) == [
        {
            **fields,
            "first": 2,
            "last": 3,
            "passed": 2,
            "inside_below_rim": 1,
            "contained": 1,
            "first_contained": 3,
        }
    ]
    for field, replacement, reason in (
        ("state_sha256", "other", "state sequence"),
        ("native_first", 0, "First D2"),
        ("center_xy_mm", 21, "Center outside"),
        ("side_margin_mm", float("nan"), "Invalid"),
    ):
        changed = tmp_path / f"{field}.csv"
        assembly.save(changed, [rows[0], {**rows[1], field: replacement}, *rows[2:]])
        with pytest.raises(ValueError, match=reason):
            assembly.verify(tmp_path, changed)
    truncated = tmp_path / "partial.csv"
    assembly.save(truncated, rows[:-1])
    with pytest.raises(ValueError, match="Incomplete"):
        assembly.verify(tmp_path, truncated)


def test_all_published_partial_assemblies_start_above_the_rim():
    import csv
    from collections import defaultdict

    from report import autonomous

    rows = defaultdict(list)
    with (autonomous.DATA / "assembly-fit.csv").open() as stream:
        for record in csv.DictReader(stream):
            assert record["search"] == "801"
            rows[record["panel"], int(record["slot"]), int(record["scene"])].append(record)

    cases = {
        ("search", 5, 23): ([236], 765, 24.9389, 24.8379),
        ("search", 6, 23): ([246], 755, 25.1679, 31.5489),
        ("validation", 5, 4): ([236], 765, 52.5114, -4.0106),
        ("validation", 5, 5): ([236, 241, 242], 764, 34.1163, 38.9839),
    }
    assert rows.keys() == cases.keys()
    for key, (switches, passed, low_at_first, high_at_end) in cases.items():
        trace = rows[key]
        steps = [int(t["action"]) for t in trace]
        assert steps == list(range(1, 1001))
        ok = [t["native_first"] == "1" for t in trace]
        assert [i for i in steps if i > 1 and ok[i - 1] != ok[i - 2]] == switches
        assert sum(ok) == passed and ok[-1]
        assert float(trace[ok.index(True)]["bottom_above_rim_mm"]) == low_at_first
        assert float(trace[-1]["top_above_rim_mm"]) == high_at_end
        below = [
            t
            for t in trace
            if float(t["side_margin_mm"]) >= 0 and -38 <= float(t["top_above_rim_mm"]) <= 0
        ]
        if key[-1] == 4:
            assert below == trace[238:]
            assert all(t["native_first"] == "1" for t in below)
            assert all(float(t["bottom_above_rim_mm"]) < -38 for t in below)
            assert min(float(t["bottom_above_rim_mm"]) for t in below) == -46.1738
            for t in trace[259:]:
                assert float(t["side_margin_mm"]) == 3.4401
                assert float(t["top_above_rim_mm"]) == -4.0106
                assert float(t["bottom_above_rim_mm"]) == -38.0106
        else:
            # At reset it can be below rim height elsewhere on the table.
            after_release = trace[ok.index(True) :]
            assert not below and min(float(t["top_above_rim_mm"]) for t in after_release) > 0


def test_assembly_viewer_matches_all_frames_and_clips():
    import json

    from report import assembly_view

    page = assembly_view.page()
    assert page == (assembly_view.DATA / "assembly.html").read_text()
    cases = json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])
    assert [r["file"] for r in cases] == [
        "assembly-801-5-4.mp4",
        "assembly-801-5-5.mp4",
        "assembly-801-5-23.mp4",
        "assembly-801-6-23.mp4",
    ]
    assert [sum(t[0] for t in r["rows"]) for r in cases] == [765, 764, 765, 755]
    assert [cases[1]["rows"][k - 1][0] for k in (240, 241, 242)] == [1, 0, 1]
    assert cases[0]["rows"][238][-1] < 0
    assert "__SCRIPT_HASH__" not in page and "__ASSEMBLY_CASES__" not in page
