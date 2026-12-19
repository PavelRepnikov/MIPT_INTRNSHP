"""Independent paired uncertainty, diagnostic exports and inline data safety."""

from collections import Counter

import pytest

from rewind import export, intervals, paper, projection, scoring, view


def panel():
    """Include both signs, repeated scene effects, and one constant contrast."""
    rows = []
    for p in range(20):
        for scene in range(64):
            base = int((p + scene) % 4 == 0)
            rows.append(
                {
                    "group": "seen" if p < 10 else "new",
                    "parent": p,
                    "scene": scene,
                    "trigger": 59,
                    "original": base,
                    "straight": base,
                    "center": int((p + scene * 2) % 7 == 0),
                    "selected": int((p + scene * 3) % 5 == 0),
                }
            )
    return rows


def test_independent_layout_recount_matches_all_intervals_and_rejects_bad_rows():
    rows = panel()
    report = scoring.assessment(rows)
    intervals.verify(list(reversed(rows)), report)
    with pytest.raises(ValueError, match="Duplicate"):
        intervals.verify(rows + [rows[-1]], report)
    with pytest.raises(ValueError, match="Missing"):
        intervals.verify(rows[:-1], report)
    report["seen"]["selected"]["layout_interval_pp"][1] += 1
    with pytest.raises(ValueError, match="interval differs"):
        intervals.verify(rows, report)


def test_supplement_reuses_exact_approaches_and_signed_contrast():
    rows = panel()
    changed = [{**r, "zero_shift": r["center"]} for r in rows] + [
        {"group": "development"} for _ in range(40)
    ]
    report = {
        k: scoring.compare([r for r in rows if r["group"] == k], "selected", "center")
        for k in ("seen", "new")
    }
    intervals.verify_retreat(rows[::-1], changed[::-1], report)
    with pytest.raises(ValueError, match="Incomplete"):
        intervals.verify_retreat(rows, changed[:-1], report)
    changed[0]["trigger"] = 10
    with pytest.raises(ValueError, match="Changed alert"):
        intervals.verify_retreat(rows, changed, report)


def test_ten_omissions_do_not_use_the_four_withheld_results():
    data = [
        {
            "parent": p,
            "move": m,
            "trigger": 50,
            "steps": 80,
            "win": int((m == 2 and p == 1) or (m == 5 and p > 1 and s == 0)),
        }
        for p in range(1, 11)
        for s in range(4)
        for m in range(2, 32)
    ]
    original = export.withheld(data)
    assert Counter(row["chosen"] for row in original) == {5: 10}
    assert [r["withheld_wins"] for r in original] == [0] + [1] * 9
    for row in data:
        if row["parent"] == 1:
            row["win"] = int(row["move"] == 5)
    changed = export.withheld(data)
    assert changed[0]["chosen"] == original[0]["chosen"]
    assert changed[0]["training_wins"] == original[0]["training_wins"]
    assert changed[0]["withheld_wins"] == 4


def test_viewer_data_cannot_close_a_script_element():
    page = view.render({"demo": "</script>"})
    assert b'"demo":"\\u003c/script>"' in page
    assert b"__EVIDENCE_JSON__" not in page
    assert view.decode("") is None
    assert view.decode("0") == 0
    assert view.decode("False") is False
    assert view.decode("11 19 29") == "11 19 29"


def test_early_progress_is_measured_before_counting_successful_endings():
    def branch(scene, move, won, first):
        return {"parent": 2, "scene": scene, "move": move, "win": won, "first_closer": first}

    example = [
        branch(9, -1, 0, 1),
        branch(9, 0, 1, 1),
        branch(9, 2, 1, 3),
        branch(9, 5, 1, 3),
        branch(7, 2, 1, 10),
        branch(7, 5, 0, 2),
        branch(7, 6, 0, None),
    ]
    rows = export.patience(example)
    assert rows[0]["trials_kept"] == 0
    assert rows[1]["wins_kept"] == 0
    assert rows[2]["wins_kept"] == 2
    assert rows[2]["cases_retaining_win"] == 1
    assert rows[9]["trials_kept"] == 4
    assert rows[9]["cases_retaining_win"] == 2
    assert rows[9]["best_single_count"] == 2


def test_paper_and_browser_round_ties_in_both_directions():
    assert paper.signed(4 / 640 * 100) == "+0.63"
    assert paper.signed(-0.625) == "-0.63"
    assert paper.signed(61 / 640 * 100) == "+9.53"


def test_projection_pairs_hold_program_fixed_and_score_ties_as_half():
    rows = [(1, 120, 1), (2, 100, 1), (2, 100, 0), (3, 80, 0)]
    assert projection.compare(rows, within=True) == {
        "programs": 1,
        "pairs": 1,
        "higher": 0,
        "tied": 1,
        "fraction": 0.5,
    }
    assert projection.compare(rows, within=False)["fraction"] == 3.5 / 4
    assert projection.compare(rows[:2], within=False)["fraction"] is None


def test_projection_changes_only_include_warnings_where_the_outcome_flips():
    key = {"group": "new", "parent": 16, "scene": 100, "trigger": 53}
    warning = dict(key, projection_mm=123.4, win=1)
    trial = dict(key, selected=1, zero_shift=1)
    comparison = projection.analyze([warning], [trial, dict(trial, scene=101, trigger=None)])
    assert comparison["new"]["all"]["starts"] == 1
    assert comparison["new"]["changed"]["starts"] == 0
    change = projection.analyze([warning], [dict(trial, zero_shift=0)])
    assert change["new"]["changed"]["starts"] == 1
    for wrong in (
        dict(trial, trigger=54),
        dict(trial, parent=15),
        dict(trial, selected=0),
        dict(trial, zero_shift=2),
    ):
        with pytest.raises(ValueError):
            projection.analyze([warning], [wrong])
    with pytest.raises(ValueError, match="Duplicate"):
        projection.analyze([warning], [trial, trial])
    with pytest.raises(ValueError, match="Missing"):
        projection.analyze([], [trial])
    with pytest.raises(ValueError):
        projection.analyze([dict(warning, projection_mm=float("nan"))], [trial])
