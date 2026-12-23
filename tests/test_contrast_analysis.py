"""Verify experimental units, comparison denominators and ambiguity of self-reports."""

import pytest

from contrast import analysis, check, exposure, stats
from tests.test_contrast import material


def test_randomization_keeps_search_pairs_intact():
    _, units = material()
    permutations = list(stats.assignments(units))
    assert len(permutations) == len(set(permutations)) == 200
    assert all(len(p) == 5 for p in permutations)
    for k in units:
        assert sum(k in p for p in permutations) == 100
    null = stats.randomization(units, dict.fromkeys(units, 0))
    assert null["distribution"] == {"0": 200} and null["two_sided_p"] == 1
    unanimous = stats.randomization(units, dict.fromkeys(units, 7))
    assert unanimous["observed"] == 70 and unanimous["two_sided_p"] == 0.01
    with pytest.raises(ValueError, match="one measured change"):
        stats.randomization(units, {})


def test_native_contingency_and_unchanged_denominator():
    _, units = material()
    data = {
        "order": list(units),
        "units": units,
        "picks": {p: {"new": {"standard": "C.1", "paired": None}} for p in units},
    }
    index = {}
    for path, u in units.items():
        for key in ("B.0", "C.1"):
            index[path, "test", key] = [
                {
                    "index": i,
                    "seed": s,
                    **dict.fromkeys(stats.metrics(u["task"]), 0),
                    "success": int(i < 2),
                }
                for i, s in enumerate(u["panels"]["test"])
            ]
    result = list(stats.contrasts(data, index))
    totals = list(stats.totals(result))
    row = next(
        t
        for t in totals
        if t["task"] == "all" and t["metric"] == "success" and t["comparison"] == stats.BOTH
    )
    assert row["n"] == 1280 and row["base"] == row["losses"] == 20
    assert row["both"] == row["gains"] == row["candidate"] == 0
    assert row["without_one_min"] == row["without_one_max"] == -18
    assert all(t["task"] == "assembly" for t in totals if t["metric"] == "second_grasp")


def test_late_witness_is_not_a_causal_claim():
    t = {
        "fault": 0,
        "status": "matched",
        "run": 1,
        "effect": 1,
        "run_at": 5,
        "witness_at": 3,
        "effect_at": 8,
        "samples": 12,
        "steps": 12,
    }
    flags = analysis.classify(t)
    assert flags["positive"] == flags["early"] == 1 and not flags["strict"]
    empty = dict(t, run=None, run_at=None, effect=None, effect_at=None)
    assert analysis.classify(empty)["untriggered"]
    assert analysis.status(empty) == "unknown"
    assert analysis.status(dict(empty, run=0)) == "inactive"
    assert analysis.status(dict(t, effect=None)) == "no_later_check"
    assert analysis.status(dict(t, effect=0)) == "negative"
    assert analysis.status(dict(empty, status="invalid")) == "no_record"
    summary = analysis.counts([t, dict(t, fault=1), empty])
    assert summary["fault"] == summary["unknown"] == summary["positive"] == 1
    assert summary["count_positive"] == 2


def test_forecast_uses_only_validation_and_unchecked_ties_are_visible():
    row = {
        "slot": 1,
        "unit": "u",
        "task": "peg",
        "case": 1,
        "repeat": 1,
        "turn": 1,
        "arm": "paired",
        "name": "C",
        "accepted": 1,
    }
    t = {
        "fault": 0,
        "status": "matched",
        "run": 1,
        "effect": 1,
        "run_at": 5,
        "witness_at": 8,
        "effect_at": 8,
        "samples": 12,
        "steps": 12,
        "success": 0,
        "lift": 0,
        "next": 0,
    }
    missing = dict(t, effect=None, effect_at=None, witness_at=None)
    data = {"rows": {"u": {"C": {"reports": {"bet": "2>1"}, "versions": [{}, {}, {}]}}}}
    index = {
        ("u", "fork", "C.2"): [t] * 6,
        ("u", "fork", "C.1"): [missing] * 6,
        ("u", "validation", "C.2"): [missing] * 12,
        ("u", "validation", "C.1"): [t] * 12,
    }

    def rate():
        return next(analysis.forecasts(data, index, [row]))

    assert rate()["verdict"] == "reversed"
    assert rate()["val_j_without_i"] == 12 and rate()["val_both_checked"] == 0
    assert rate()["train_i_without_j"] == 6 and rate()["train_both_i"] == 0
    index["u", "validation", "C.2"] = [dict(t, effect=0, effect_at=None, witness_at=None)] * 12
    assert rate()["val_j_without_i"] == 0 and rate()["val_both_checked"] == 12
    assert rate()["val_both_j"] == 12 and rate()["val_both_i"] == 0
    index["u", "validation", "C.2"] = [missing] * 12
    index["u", "validation", "C.1"] = [missing] * 12
    assert rate()["verdict"] == "tie" and rate()["val_j_checked"] == 0
    data["rows"]["u"]["C"]["versions"] = []
    assert rate()["verdict"] == "unavailable" and rate()["val_j_checked"] is None


def test_missing_detail_and_duplicate_opportunities():
    base = {
        "unit": "a",
        "turn": 1,
        "arm": "standard",
        "task": "peg",
        "index": 1,
        "left": "A.0",
        "right": "B.0",
        "standard": 0,
        "paired": 1,
        "both_H": 1,
        "seen": 0,
        "with_readings": 0,
        "group": "different_next",
        "kind": "parent",
    }
    rows = [base, dict(base, arm="paired", seen=1)]
    s = next(
        r
        for r in exposure.summary(rows)
        if r["phase"] == "first"
        and r["task"] == "all"
        and r["arm"] == "all"
        and r["group"] == "different_next"
    )
    assert s["rows"] == s["paired_rows"] == 2
    assert s["pairs"] == s["layouts"] == s["seen_pairs"] == s["paired_pairs"] == 1
    assert s["standard_rows"] == 0 and s["with_readings"] == 0


def test_independent_reassignment_verifies_full_distribution():
    _, units = material()
    effects = {p: (i % 4 - 1) * (i % 3 + 1) for i, p in enumerate(units)}
    results = {p: {"new": {"standard": 20, "paired": 20 + y}} for p, y in effects.items()}
    assert check.allocation_test(units, results) == stats.randomization(units, effects)
    with pytest.raises(ValueError, match="randomized pairs"):
        check.allocation_test(units, {})
