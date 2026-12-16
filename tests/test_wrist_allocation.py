from copy import deepcopy
from itertools import combinations, product
from statistics import mean

import pytest

from wrist import allocate


def founders(counts):
    return [
        {
            "status": "evaluated",
            "arrivals": n,
            "policy": f"p{i}",
            "request": f"r{i}",
            "generation": f"g{i}",
            "wins": 0,
        }
        for i, n in enumerate(counts)
    ]


def sample():
    values = []
    for a, b, w, e in [(2, 1, 1, 0), (0, 1, 0, 0), (3, 2, 1, 1), (3, 2, 0, 0)]:
        row = {
            "sites": 4,
            "choice": "phase" if w else "fresh",
            "other_view": "phase" if e else "fresh",
            "mismatch": w != e,
        }
        for method, outcome in [("edit", a), ("fresh", b)]:
            row[method + "_wins"] = outcome
            for key in ["attempts", "input", "output", "unknown", "lost"]:
                row[method + "_" + key] = 0
        values.append(row)
    return values


def test_same_founder_twice_and_matching_reply():
    left = founders([1, 1, None])
    right = founders([0, 2, None])
    row = allocate.pair(2, "wrist", left, right)
    assert row["choice"] == "fresh"
    assert row["other_view"] == "wrist" and row["mismatch"]
    right[1]["generation"] = "different"
    with pytest.raises(ValueError, match="initial programs"):
        allocate.pair(2, "phase", left, right)


def test_allocation_counts_keep_tied_assignments_together():
    data = sample()
    results = allocate.analysis(data)
    for view, field in [("choice", "primary"), ("other_view", "fresh_view")]:
        n = sum(r[view] == "phase" for r in data)
        values = [
            sum(r["edit_wins"] if i in subset else r["fresh_wins"] for i, r in enumerate(data))
            for subset in combinations(range(len(data)), n)
        ]
        observed = sum(r["edit_wins"] if r[view] == "phase" else r["fresh_wins"] for r in data)
        row = results[field]
        assert row["wins"]["random"] == mean(values)
        assert row["allocations"] == len(values)
        assert row["below"] == sum(v < observed for v in values)
        assert row["tied"] == values.count(observed)
        assert row["above"] == sum(v > observed for v in values)
        assert row["effect_pp"] == pytest.approx(100 * (observed - mean(values)) / 16)
    assert results["matched_only"]["pairs"] == 3
    assert len(results["omit_one_pp"]) == len(data)


def test_lost_bounds_match_all_native_outcome_combinations():
    rows = sample()
    gaps = [(0, "edit"), (2, "fresh"), (1, "edit"), (3, "fresh")]
    for i, arm in gaps:
        rows[i][arm + "_lost"] = 1
    vals = []
    for bits in product([0, 1], repeat=len(gaps)):
        alternative = deepcopy(rows)
        for (i, arm), value in zip(gaps, bits, strict=True):
            alternative[i][arm + "_wins"] += value
            alternative[i][arm + "_lost"] = 0
        vals.append(allocate.compare(alternative)["effect_pp"])
    assert allocate.compare(rows)["interruption_bounds_pp"] == pytest.approx([min(vals), max(vals)])


@pytest.mark.parametrize("arm", ["fresh", "wrist"])
def test_allocation_has_no_leverage_at_extremes(arm):
    result = allocate.compare([{**row, "choice": arm} for row in sample()])
    assert result["tied"] == result["allocations"] == 1
    assert result["effect_pp"] == 0
    assert allocate.compare([]) is None
