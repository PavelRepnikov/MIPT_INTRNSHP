"""Cross-layout summaries use matched trials, including unchanged and missing programs."""

from itertools import product

import numpy as np
import pytest

from report import transfer_stats as stats


def _example():
    scores = {
        "1116-1": [0, 1, 1, 0],
        "1116-4": [0, 0, 1, 0],
        "1116-7": [1, 1, 0, 1],
        "1111-1": [1, 0, 0, 0],
    }
    design = {
        "roles": [
            {"seed": 1116, "founder": "1116-1", "selected": "1116-4", "final": "1116-7"},
            {"seed": 1111, "founder": "1111-1", "selected": "1111-1", "final": "1111-1"},
        ],
        "policies": {q: "hash" + q for q in scores},
        "development_scenes": [20, 24, 40, 65],
    }
    rows = [
        {
            "seed": int(p.split("-")[0]),
            "program": p,
            "scene": s,
            "outcome": "success" if y else "truncated",
            "lifted": 1,
            "entered": y,
            "success": y,
        }
        for p, v in scores.items()
        for s, y in zip(design["development_scenes"], v, strict=True)
    ]
    return design, rows


def test_repeated_layout_and_leader_do_not_multiply_executions():
    design, rows = _example()
    data, details = stats.summarize(design, rows, draws=20)
    assert data["executions"]["executed"] == 16 and data["executions"]["successes"] == 7
    assert len(details) == 6 and sum(e["executed"] for e in details) == 24
    assert [r["successes"] for r in data["roles"].values()] == [3, 2, 4]
    delta = data["comparisons"]["final_minus_founder"]
    assert (delta["recovered"], delta["lost"], delta["retained"], delta["neither"]) == (2, 1, 2, 3)
    assert delta["changed_program"] == 1 and delta["searches_tied"] == 1
    assert delta["difference_pp"] == 12.5 and delta["difference_bounds_pp"] == [12.5, 12.5]
    assert delta["omit_search_pp"] == [0, 25]
    assert delta["omit_layout_pp"] == pytest.approx([0, 100 / 3])
    assert delta["by_search"][0]["recovered"] == [20, 65]
    assert data["comparisons"]["final_minus_selected"]["difference_pp"] == 25
    assert list(stats.examples(data)) == [
        ("recovered", "1116-1", "1116-7", 20),
        ("lost", "1116-1", "1116-7", 40),
    ]


def test_omissions_are_bounded_by_assigning_only_distinct_missing_executions():
    design, rows = _example()
    # Includes two different missing programs in one pair and a shared one in another.
    indices = [0, 2, 9, 10, 12]
    for i in indices:
        rows[i].update(success=None, outcome="missing", lifted=None, entered=None)
    data, _ = stats.summarize(design, rows, draws=20)
    delta = data["comparisons"]["final_minus_founder"]
    assert delta["incomplete"] == 4 and delta["complete"] == 4
    assert "difference_pp" not in delta and "crossed_interval_pp" not in delta
    exact = []
    for replacements in product((0, 1), repeat=len(indices)):
        scores = [r["success"] for r in rows]
        for i, v in zip(indices, replacements, strict=True):
            scores[i] = v
        exact.append(100 * (sum(scores[8:12]) - sum(scores[:4])) / 8)
    assert delta["difference_bounds_pp"] == [min(exact), max(exact)]
    assert data["executions"]["executed"] == 11


def test_sensitivity_resamples_the_grid_instead_of_individual_trials():
    delta = np.array([[0, 1, -1, 1], [0, 0, -1, 1], [0, 1, 0, 0]])
    fixed, crossed = [], []
    rng = np.random.default_rng(20261214)
    for _ in range(417):
        i = rng.choice(3, 3, replace=True)
        j = rng.choice(4, 4, replace=True)
        fixed.append(100 * delta[i].mean())
        crossed.append(100 * delta[i][:, j].mean())
    result = stats._sensitivity(delta, draws=417)
    for samples, key in [(fixed, "search_interval_pp"), (crossed, "crossed_interval_pp")]:
        assert result[key] == pytest.approx(np.percentile(samples, [2.5, 97.5]))
    for axis, key in [(0, "omit_search_pp"), (1, "omit_layout_pp")]:
        values = [100 * np.delete(delta, i, axis).mean() for i in range(delta.shape[axis])]
        assert result[key] == pytest.approx([min(values), max(values)])
    mirrored = stats._sensitivity(-delta, draws=417)
    for k, (a, b) in result.items():
        assert mirrored[k] == pytest.approx([-b, -a])


def test_transfer_requires_one_cell_per_frozen_assignment():
    design, rows = _example()
    for broken in (rows[1:], rows + [rows[0]], [rows[0], *rows[:-1]]):
        with pytest.raises(ValueError, match="one assignment"):
            stats.summarize(design, broken)
    with pytest.raises(ValueError, match="another search"):
        stats.summarize(design, [{**rows[0], "seed": 1111}, *rows[1:]], draws=20)
