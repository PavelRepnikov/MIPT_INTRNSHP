"""The paper reports complete search denominators, including zeros and unused budgets."""

import pytest

from wrist import check, paper


def test_native_uses_assigned_episodes_and_area_starts_at_zero():
    curve = {arm: [0, 3, 10] for arm in paper.ARMS}
    method = {"wins": 90, "assigned": 1800, "any": 8, "five": 3}
    test = {
        "wins": 3,
        "losses": 4,
        "ties": 33,
        "effect_pp": -0.003,
        "paired_95_pp": [-2.167, 2.013],
    }
    summary = {
        "methods": dict.fromkeys(paper.ARMS, method),
        "contrasts": {pair: {"test": test} for pair in check.PAIRS},
    }
    text = paper.outcomes(summary, curve)
    assert "B & 90 & 5.00 & 8 & 3 & 4.00" in text
    assert "W$-$B & $0.00$ & $[-2.17, 2.01]$ & 3/33/4" in text


def test_pool_sizes_are_identified_by_cost_and_bounds_keep_the_sign():
    decision = {"edits": 19, "rate": {"rule": 3.2, "random": 1.0}, "effect_pp": 2.2}
    choices = {k: {"primary": decision} for k in ("wrist", "phase")}
    four = {"searches": 4, "rate": 1.5, "vs_one_pp": -1.5}
    one = {"searches": 1, "rate": 3.0}
    pool = {"budgets": [four, one], "four_vs_one_omit_pp": [-0.002, -2.501, 1.212]}
    text = paper.computation(choices, dict.fromkeys(paper.ARMS, pool))
    assert "W or E & 19 & 3.20 & 1.00 & $+2.20$" in text
    assert "E & 3.00 & 1.50 & $-1.50$ & $[-2.50, 1.21]$" in text


def test_costs_keep_recorded_work_distinct_from_assignments():
    stage = {"counts": {"episodes": 180, "actions": 12504}, "timing": {"active_s": 1800}}
    summary = {"stages": dict.fromkeys(("search", "validation", "test"), stage)}
    probe = {"usage": {**stage, "episodes": 192}}
    additional = {"usage": {**stage, "episodes": 224}}
    deployment = {"usage": {**stage, "episodes": 320}}
    text = paper.costs(summary, probe, additional, deployment)
    assert "Search & 9,600 & 180 & 12,504 & 0.50" in text
    assert "Selected & 192 & 180" in text
    assert "Remaining & 224 & 180" in text
    assert "Transfer & 320 & 180" in text


def test_materials_reject_rehearsals(tmp_path, monkeypatch):
    monkeypatch.setattr(paper.audit_tables, "summary", lambda root: {"study": "demo"})
    with pytest.raises(ValueError, match="frozen pilot"):
        paper.materials(tmp_path, tmp_path)
    assert not list(tmp_path.iterdir())


def test_screening_separates_equal_spend_from_full_panel():
    two = {"positions": 480, "wins": 7, "cost": 1600}
    race = {
        **two,
        "wins": 8,
        "changed": 11,
        "gains": 4,
        "losses": 3,
        "effect_pp": 100 / 480,
        "order_effect_pp": -0.035,
    }
    pool = {"two": two, "race": race, "all": {**two, "wins": 9, "cost": 5320}}
    screen = dict.fromkeys(paper.ARMS, pool)
    assert "B & 7 & 8 & 11 & 4 & 3 & $+0.21$ & $-0.04$ & 9 & 5,320" in paper.screening_rows(screen)
    race["cost"] = 1601
    with pytest.raises(ValueError, match="Unbalanced"):
        paper.screening_rows(screen)
    two["positions"] = 1800
    with pytest.raises(ValueError, match="screening holdouts"):
        paper.screening_rows(screen)


def test_combined_choice_uses_new_layouts_and_frozen_assignment_reference():
    contrasts = {
        "effect_pp": 0.6,
        "layout_95_pp": [-0.24, 0.75],
        "omit_17_38_pp": -0.25,
    }
    methods = {
        k: {"rate": v}
        for k, v in zip(
            ("phase", "wrist", "fresh", "phase_rule", "phase_random", "wrist_rule", "wrist_random"),
            (3, 1, 1.5, 2.1, 1.5, 1.4, 0.8),
            strict=True,
        )
    }
    study = {
        "distinct": 78,
        "starts": 128,
        "budgets": [
            {
                "searches": n,
                "methods": methods,
                "contrasts": dict.fromkeys(("phase", "wrist"), contrasts),
            }
            for n in (4, 1)
        ],
    }
    text = paper.transfer_rows(study)
    assert "1 & B or E & 1.50 & 3.00 & 2.10 & 1.50" in text
    assert "4 & W or E & 1.50 & 1.00 & 1.40 & 0.80 & $+0.60$ & $[-0.24, 0.75]$ & $-0.25$" in text
    study["starts"] = 45
    with pytest.raises(ValueError, match="deployment panel"):
        paper.transfer_rows(study)


def test_intervention_does_not_contribute_misses_to_assessment():
    arm = {
        "misses": 1427,
        "median_mm": 4.81,
        "within_1_mm": 77,
        "within_5_mm": 800,
        "closest": {"depth": 1427, "success": 20, "no_action": 5},
        "masked_comparisons": {"delta_gap_at_five_mm": {"n": 34, "closer": 24, "farther": 4}},
    }
    text = paper.geometry_rows({"methods": dict.fromkeys(paper.ARMS, arm)})
    assert "E & 1,427 & 4.81 & 77 & 800 & 1,427 & 0 & 34 & 24 & 4" in text


def test_public_warning_precision_and_coverage_are_distinct():
    info = {
        "episodes": 9984,
        "flagged": 20,
        "first_matches": 4,
        "any_matches": 7,
        "precision": 0.2,
        "coverage": 0.05,
        "flagged_successes": 2,
    }
    empty = {
        **info,
        "flagged": 0,
        "first_matches": 0,
        "any_matches": 0,
        "precision": None,
        "coverage": 0,
        "flagged_successes": 0,
    }
    summary = {
        "replayed": 9984,
        "rules": {"camera": info, "rigid": empty, "without_progress": info},
    }
    text = paper.advance_rows(summary)
    assert "Camera with fallback & 20 & 4 & 20.00 & 5.00 & 7 & 2" in text
    assert "Pickup grip only & 0 & 0 & --- & 0.00 & 0 & 0" in text
    empty["episodes"] = 125
    with pytest.raises(ValueError, match="motion panel"):
        paper.advance_rows(summary)


def test_continuous_tip_rows_keep_the_two_layout_panels_separate():
    tool = {"correct": 5, "flags": 10, "precision": 0.5, "coverage": 0.25, "any": 8, "wins": 0}
    tip = {**tool, "correct": 8, "precision": 0.8, "coverage": 0.4}
    data = {
        "deployment": {"n": 9984, "physical": 100, "updated": {**tip, "coverage": 0.08}},
        "validation": {"n": 2020, "physical": 20, "tool": tool, "updated": tip},
    }
    text = paper.travel_rows(data)
    assert "Tip when visible & 10 & 8 & 80.00 & 8.00 & 8 & 0" in text
    assert "Validation, tool & 10 & 5 & 50.00 & 25.00 & 8 & 0" in text
    assert "Validation, tip & 10 & 8 & 80.00 & 40.00 & 8 & 0" in text
    data["validation"]["physical"] = 100
    with pytest.raises(ValueError, match="travel coverage"):
        paper.travel_rows(data)
