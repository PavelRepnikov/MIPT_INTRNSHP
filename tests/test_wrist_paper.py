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
    text = paper.costs(summary, probe, additional)
    assert "Search & 9,600 & 180 & 12,504 & 0.50" in text
    assert "Selected & 192 & 180" in text
    assert "Remaining & 224 & 180" in text


def test_materials_reject_rehearsals(tmp_path, monkeypatch):
    monkeypatch.setattr(paper.audit_tables, "summary", lambda root: {"study": "demo"})
    with pytest.raises(ValueError, match="frozen pilot"):
        paper.materials(tmp_path, tmp_path)
    assert not list(tmp_path.iterdir())
