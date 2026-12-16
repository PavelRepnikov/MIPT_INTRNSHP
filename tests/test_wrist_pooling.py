"""An exact subset calculation, with no simulator, provider or private ranking signal."""

from fractions import Fraction
from itertools import combinations, product
from math import comb

import pytest

from search import logs
from wrist import pooling, protocol


@pytest.mark.parametrize("scores", [[-1, 0, 0, 1, 2], [1] * 6, [0, 1, 0, 2, 2, 1, 2], [-1] * 4])
def test_exact_weights_equal_uniform_enumeration_with_random_ties(scores):
    n = len(scores)
    for k in range(1, n + 1):
        mass = [Fraction(0)] * n
        for subset in combinations(range(n), k):
            top = max(scores[i] for i in subset)
            tied = [i for i in subset if scores[i] == top]
            for i in tied:
                mass[i] += Fraction(1, comb(n, k) * len(tied))
        assert pooling.weights(scores, k) == mass


def test_missing_assessment_bounds_respect_reused_outcomes():
    rows = [
        {"score": s, "wins": w, "input": 100, "output": 15, "unknown": 0, "lost": 1}
        for s, w in [(0, 2), (4, 7), (1, 5), (2, 1)]
    ]
    calc = pooling.returns(rows, 2, verify_weights=False)
    effects = []
    for flags in product([0, 1], repeat=len(rows)):
        complete = [
            {**r, "wins": r["wins"] + x, "lost": 0} for r, x in zip(rows, flags, strict=True)
        ]
        effects.append(pooling.returns(complete, 2, verify_weights=False)["vs_one_pp"])
    assert (calc["low_pp"], calc["high_pp"]) == pytest.approx((min(effects), max(effects)))
    assert calc["available_five"] == pytest.approx(5 / 6)
    assert calc["chosen_five"] <= calc["available_five"]
    assert calc["assignments"] == 240 and calc["expected_input"] == 200
    assert calc["expected_output"] == 30 and calc["expected_unknown"] == 0


def test_validation_only_scores_include_absent_search(tmp_path, monkeypatch):
    plan = protocol.schedule(demo=True)
    monkeypatch.setattr(pooling, "SIZES", (1,))
    selected = {}
    for arm in protocol.METHODS:
        job = f"PegInsertionSide-v1/1116/{arm}"
        rows = []
        for stop in (3, 5):
            item = {
                "checkpoint": stop,
                "slot": None if arm == "fresh" else 1,
                "policy": None if arm == "fresh" else "new",
            }
            result = "empty" if arm == "fresh" else "truncated"
            rows.append(
                {**item, "wins": 0, "trials": [{"scene": i, "outcome": result} for i in (4, 5)]}
            )
        choice = item if arm != "fresh" else dict.fromkeys(item)
        folder = tmp_path / "validation" / job
        folder.mkdir(parents=True)
        logs.write(folder / "panel.json", {"selected": choice, "curve": rows})
        selected[job] = choice
    rows = pooling.locked_rows(plan, tmp_path, selected)
    assert [r["score"] for r in rows] == [0, 0, -1]
    assert all(r["weight_1"] == "1" for r in rows)
    selected[next(iter(selected))]["policy"] = "unselected"
    with pytest.raises(ValueError, match="committed selection"):
        pooling.locked_rows(plan, tmp_path, selected)


def test_diagnostic_result_cannot_change_a_frozen_weight():
    rows = [
        {"score": 0, "weight_1": "1", "wins": 4, "lost": 0, "input": 1, "output": 2, "unknown": 0}
    ]
    assert pooling.returns(rows, 1)["rate"] == 12.5
    rows[0]["weight_1"] = "0"
    with pytest.raises(ValueError, match="frozen"):
        pooling.returns(rows, 1)


def test_empty_selection_receives_structural_zero_and_pays_all_slots():
    data = {"rows": [{"job": "empty", "slot": None}]}
    costs = [{"job": "empty", "input": "", "output": ""}] * 10
    (row,) = pooling.join(data, costs, [])
    assert row["wins"] == row["lost"] == 0 and row["unknown"] == row["calls"] == 10
    with pytest.raises(ValueError, match="proposal budget"):
        list(pooling.join(data, costs[:-1], []))
