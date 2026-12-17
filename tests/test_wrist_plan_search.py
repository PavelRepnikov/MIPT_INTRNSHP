from fractions import Fraction
from itertools import permutations, product

import numpy as np
import pytest

from wrist import plan_search as plan


def test_decision_weights_match_explicit_permutations_for_every_quota():
    # Include two empty branches, opposite preferences, and an all-zero draw.
    score_sets = [[[-1, -1], [0, 2], [2, 0], [1, 1]], [[0, 0]] * 4, [[-1, -1]] * 4]
    samples = list(product(score_sets, product([False, True], repeat=4)))
    rows, routes = map(np.array, zip(*samples, strict=True))
    observed, matched, fresh = plan.decisions(rows, routes)
    for i, (scores, route) in enumerate(samples):
        for result, options in (
            (observed, [route]),
            (matched, list(permutations(route))),
            (fresh, [(False,) * 4]),
        ):
            expected = [[Fraction(0), Fraction(0)] for _ in route]
            for bits in options:
                ranks = [s[b] for s, b in zip(scores, bits, strict=True)]
                for j, v in enumerate(ranks):
                    if v == max(ranks):
                        expected[j][bits[j]] += Fraction(1, len(options) * ranks.count(v))
            assert result[i].tolist() == [[w * plan.UNITS for w in pair] for pair in expected]


def test_wins_follow_branch_and_scene_across_chunks():
    scenes = np.arange(6 * 2 * 5).reshape(6, 2, 5) % 2
    quartet = np.array([[0, 2, 1, 5]] * 1027)
    weights = np.zeros((len(quartet), 4, 2), dtype=np.int16)
    weights[:, 0, 1] = plan.UNITS
    weights[:, 2, 0] = -plan.UNITS
    weights[1024] = -weights[1024]
    result = plan.contrasts(scenes, quartet, weights)
    expected = plan.UNITS * (scenes[0, 1] - scenes[1, 0])
    np.testing.assert_array_equal(result[0], expected)
    np.testing.assert_array_equal(result[1024], -expected)


@pytest.mark.parametrize(
    "matrix",
    [
        [[0, 0], [0, 0]],
        [[-144, -144], [144, 144]],
        [[0, 144], [0, 144]],
        [[-144, 144], [144, -144]],
        [[36, 0, -12], [4, 72, 48]],
    ],
)
def test_shared_start_variance_matches_every_small_redraw(matrix):
    delta = np.array(matrix, dtype=np.int16)
    summary = plan.decompose(delta)
    b, n = 2, 3
    draws = [
        delta[np.ix_(rows, cols)].mean() * 100 / plan.UNITS
        for rows in product(range(len(matrix)), repeat=b)
        for cols in product(range(len(matrix[0])), repeat=n)
    ]
    assert summary["effect_pp"] == pytest.approx(np.mean(draws))
    assert plan.spread(summary, b, n)["sd_pp"] == pytest.approx(np.std(draws))


def test_distribution_counts_missing_selection_and_repeated_source():
    outcomes = {None: [0, 0], "A": [1, 1]}
    rows = [
        {"chosen_4": {"rule": p}, "policy": key}
        for p, key in (("1/2", None), ("1/3", "A"), ("1/6", "A"))
    ]
    table = plan.distribution(rows, outcomes, 4, "rule")
    assert table["win_count_mass"] == {"0": "1/2", "2": "1/2"}
    assert table["zero_percent"] == table["rate"] == 50
    assert table["median_wins"] == 0
    with pytest.raises(ValueError):
        plan.distribution(rows[1:], outcomes, 4, "rule")


def test_budget_shares_only_the_first_three_replies_and_charges_all_trials():
    options = plan.options({"stable": plan.decompose(np.zeros((1, 1), dtype=np.int16))})
    assert len(options) == 14
    assert options[0]["max_requests"] == 68
    assert options[0]["charged_slots"] == 80
    for o in options:
        b, n = o["quartets"], o["starts"]
        assert o["worst_excess_percent"] == 0
        assert o["search"] + o["validation"] + o["assessment"] == o["total"]
        assert o["total"] <= 19800 < plan.cost(b, n + 1)["total"]
        assert o["max_requests"] <= 960
    assert plan.cost(15, 1)["max_requests"] > 960
    with pytest.raises(ValueError):
        plan.cost(True, 45)


def test_published_decision_risks_and_sensitivity():
    assert plan.verify(plan.HERE) == 14
