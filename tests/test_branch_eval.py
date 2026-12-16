"""An independent check of the fixed-allocation reference for the continuation rule."""

from collections import Counter
from itertools import combinations, product
from math import comb
from statistics import mean

import pytest

from report import branch_eval as calc


@pytest.mark.parametrize("edits", [0, 1, 2, 3, 5, 6])
def test_exact_distribution_counts_labeled_searches_even_when_scores_repeat(edits):
    d = [-2, 0, 0, 1, 1, 1]
    reference = Counter(map(sum, combinations(d, edits)))
    assert calc.distribution(d, edits) == reference


def test_full_cohort_keeps_exact_integer_counts():
    a = calc.distribution([0] * 30, 22)
    b = calc.distribution([0] * 30, 6)
    assert calc.combine(a, b) == {0: comb(30, 22) * comb(30, 6)}


def cohort():
    data = []
    for task, m in ((calc.PEG, 2), ("other", 1)):
        for i in range(4):
            row = {
                "task": task,
                "repetition": i + 1,
                "phase_view": "phase" if i < m else "fresh",
                "fresh_view": "phase" if i >= 4 - m else "fresh",
                "different": int(i == 2),
                "phase_job": (task, i, 0),
                "fresh_job": (task, i, 1),
                "phase_two": [2, 4, 1, 1][i],
                "fresh_two": [5, 0, 0, 1][i],
            }
            for arm in calc.METHODS:
                row[arm + "_race"] = 7
                for field in calc.COSTS:
                    row[arm + "_" + field] = m + i * (2 if arm == "phase" else 10)
            data.append(row)
    return data


def test_gate_compares_within_tasks_and_recomputes_weights_after_omissions():
    data = cohort()
    results = calc.analyze(data, {})
    all_data = results["two"]["all"]
    reference = []
    for a, b in product(combinations(range(4), 2), combinations(range(4, 8), 1)):
        reference.append(
            sum(v["phase_two" if i in a + b else "fresh_two"] for i, v in enumerate(data))
        )
    score = sum(v[v["phase_view"] + "_two"] for v in data)
    assert all_data["wins"] == {
        "phase": 16,
        "fresh": 12,
        "task_preference": 14,
        "rule": score,
        "random_mean": mean(reference),
    }
    assert all_data["allocations"] == {
        "total": 24,
        "below_rule": sum(v < score for v in reference),
        "equal": reference.count(score),
        "above_rule": sum(v > score for v in reference),
    }
    assert all_data["effect_pp"] == pytest.approx((score - mean(reference)) * 100 / 3200)
    assert results["two"]["fresh_view"]["wins"]["rule"] != score
    assert results["race"]["all"]["allocations"]["equal"] == 24
    assert results["race"]["all"]["effect_pp"] == 0
    assert results["omitted_from_matched"] == [3]
    assert results["two"]["matched"]["pairs"] == 6
    assert results["two"]["matched"]["allocations"]["total"] == 9
    assert results["two"]["matched"]["wins"]["random_mean"] == 13
    assert all_data["input_tokens"]["rule"] == sum(
        p[p["phase_view"] + "_input_tokens"] for p in data
    )


def test_missing_assignment_may_help_both_choices_and_both_screening_directions():
    data = cohort()[:4]
    event = ("a", "source", 1)
    both = {
        (data[0]["phase_job"], "two"): [event, event],
        (data[0]["fresh_job"], "two"): [event],
        (data[3]["phase_job"], "two"): [event],
    }
    bound = calc.advantage(data, "two", "phase_view", both)
    assert bound["missing_bounds_pp"] == [bound["effect_pp"]] * 2
    del both[data[0]["phase_job"], "two"]
    lo, hi = calc.advantage(data, "two", "phase_view", both)["missing_bounds_pp"]
    assert hi == bound["effect_pp"]
    assert lo == pytest.approx(hi - 100 / 1600)


def test_all_phase_all_fresh_and_blank_results_have_no_advantage_over_equal_mix():
    for method in calc.METHODS:
        data = cohort()
        for row in data:
            row["phase_view"] = method
        group = calc.summarize(data, "two", {})
        assert group["effect_pp"] == 0
        assert group["allocations"]["total"] == group["allocations"]["equal"] == 1
        assert group["wins"]["rule"] == group["wins"][method]


def test_an_unbalanced_comparison_is_rejected():
    with pytest.raises(ValueError, match="one pair"):
        calc.weights(cohort()[1:], "phase_view")
