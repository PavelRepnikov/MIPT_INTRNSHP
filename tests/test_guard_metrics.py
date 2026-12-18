from itertools import product
from statistics import mean

import numpy as np
import pytest

from guard import metrics, planning
from guard.scoring import GAP, WIN

FAIL = "truncated"


@pytest.mark.parametrize("totals", [[0] * 20, [1, -3, 4, 0], [1] * 6, [9, 3, -7, 4, 2, -1]])
def test_randomization_matches_the_exhaustive_conditional_swap_distribution(totals):
    active = [v for v in totals if v]
    all_sums = [
        sum(a * b for a, b in zip(s, active, strict=True))
        for s in product([-1, 1], repeat=len(active))
    ]
    result = metrics.exact(totals)
    assert result["tail"] == sum(abs(x) >= abs(sum(totals)) for x in all_sums)
    assert result["assignments"] == len(all_sums)
    assert result["p"] == result["tail"] / len(all_sums)


def block(i, x, y, fam=None):
    entries = dict.fromkeys(planning.LABELS, "original")
    entries.update(open="x", focused="y")
    outcomes = dict.fromkeys(planning.LABELS, [FAIL] * len(x))
    outcomes.update(open=x, focused=y)
    return {"slot": i, "family": fam or str(i), "entries": entries, "outcomes": outcomes}


def test_missingness_bounds_and_no_uncertainty_for_shared_execution():
    a = block(1, [WIN, GAP, WIN], [WIN, FAIL, GAP])
    b = block(2, [GAP, FAIL, FAIL], [GAP, FAIL, FAIL])
    b["entries"]["focused"] = "x"
    row = metrics.estimate([a, b], intervals=False)["success"]["focused-open"]
    assert row["effect_pp"] == pytest.approx(-100 / 6)
    assert row["lower_pp"] == pytest.approx(-200 / 6)
    assert row["upper_pp"] == 0
    b["outcomes"]["focused"][0] = WIN
    with pytest.raises(ValueError, match="shared execution"):
        metrics.estimate([a, b], intervals=False)


def test_clustered_omissions_and_practical_threshold():
    data = [
        block(1, [FAIL], [WIN], "big"),
        block(2, [FAIL], [WIN], "big"),
        block(3, [WIN], [FAIL], "small"),
    ]
    row = metrics.estimate(data, intervals=False)["success"]["focused-open"]
    assert row["effect_pp"] == pytest.approx(100 / 3)
    assert row["sensitivity"]["equal_family_pp"] == 0
    assert row["sensitivity"]["families"]["big"]["omitting_pp"] == -100
    assert row["sensitivity"]["largest_absolute_contribution"] == "big"
    assert row["sensitivity"]["parents"][-1]["omitting_pp"] == 100
    for n in (199, 200, 201):
        item = block(1, [FAIL] * n, [WIN] + [FAIL] * (n - 1))
        value = metrics.contrast([item], "focused", "open", intervals=False)
        assert value["observed_half_point"] == (n <= 200)


def test_same_layout_draw_for_every_family_and_correct_variable_denominator():
    values = [[1, 0, 0], [-1, 1, 1], [0, 0, 1], [1, -1, 0]]
    families = ["a", "b", "a", "a"]
    rng = np.random.default_rng(planning.SEEDS["bootstrap"])
    rows = rng.integers(2, size=(211, 2))
    cols = rng.integers(3, size=(211, 3))
    effects = []
    for ids, layout in zip(rows, cols, strict=True):
        sample = [
            values[i][j]
            for k in ids
            for i, f in enumerate(families)
            if f == "ab"[k]
            for j in layout
        ]
        effects.append(100 * mean(sample))
    assert metrics.interval(values, families, 211) == pytest.approx(
        np.percentile(effects, [2.5, 97.5])
    )
    assert metrics.interval([[0, 0]], ["one"], 11) is None


def test_video_examples_use_only_observed_starts():
    data = [block(4, [WIN, FAIL, FAIL, FAIL, WIN], [FAIL, WIN, FAIL, WIN, FAIL])]
    data[0]["outcomes"]["parent"] = [GAP, WIN, WIN, "policy_error", FAIL]
    assert metrics.examples(data) == {
        "protected": [4, 2],
        "lost": [4, 3],
        "recovery": [4, 4],
        "blocked": [4, 5],
    }
