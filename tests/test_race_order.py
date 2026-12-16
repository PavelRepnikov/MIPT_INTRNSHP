from itertools import combinations
from math import comb

import numpy as np
import pytest

from report import race_eval, race_order


@pytest.mark.parametrize(
    "margin,plus,minus,n", [(0, 1, 1, 2), (-2, 6, 8, 7), (3, 2, 9, 5), (0, 0, 0, 0), (-3, 6, 2, 16)]
)
def test_shared_finalist_count_by_brute_force(margin, plus, minus, n):
    differences = [1] * plus + [-1] * minus + [0] * (16 - plus - minus)
    direct = sum(margin + sum(subset) >= 0 for subset in combinations(differences, n))
    assert race_order.ways(margin, plus, minus, n) == direct


@pytest.mark.parametrize("k", [2, 3, 7, 9, 10])
def test_one_success_needs_to_enter_the_first_round_or_be_a_finalist_by_default(k):
    screen = np.zeros((k, 20), dtype=int)
    screen[-1, 0] = 1
    counts, denom = race_order.exact(screen)
    assert denom == comb(20, 4) * comb(16, 20 - 2 * k)
    if k == 2:
        assert counts == [0, denom]
    else:
        assert counts[-1] * 5 == denom and counts[0] * 5 == 4 * denom
    screen[0, 1] = 1
    if k == 2:
        assert race_order.exact(screen)[0] == [denom, 0]
    else:
        # The last program wins if seen early and the first one's win is never observed.
        counts, _ = race_order.exact(screen)
        assert counts[-1] * 5 * 19 == denom * (16 - (20 - 2 * k))


@pytest.mark.parametrize("k", range(2, 11))
def test_vectorized_orders_match_the_frozen_40_assignment_rule(k):
    rng = np.random.default_rng(763)
    screen = rng.binomial(1, 0.12, (k, 20))
    orders = np.stack([rng.permutation(20) for _ in range(50)])
    winners = race_order.winners(screen, orders)
    group = {"priority": [{"slot": i + 1} for i in range(k)]}
    for order, winner in zip(orders, winners, strict=True):

        def observe(slot, index, layout=order):
            return bool(screen[slot - 1, layout[index]])

        selected, cost, _ = race_eval.choose(group, "race", observe)
        assert cost == 40 and selected == winner + 1


def test_identical_candidates_have_fixed_priority_and_wins():
    x = np.ones((5, 20), dtype=int)
    weights, total = race_order.exact(x)
    assert weights == [total, 0, 0, 0, 0]
    x[2, 0] = -1
    with pytest.raises(ValueError):
        race_order.exact(x)
