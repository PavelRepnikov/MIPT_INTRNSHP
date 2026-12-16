"""An alternative full-panel audit counts subsets instead of using a recurrence."""

from fractions import Fraction

import pytest

from wrist.check_transfer import probabilities


def test_equal_scores_and_fixed_assignment_size():
    rule, mixture = probabilities([(4, 4)] * 3, (0, 1, 0), 2)
    assert rule == {(0, 0): Fraction(1, 3), (1, 1): Fraction(1, 3), (2, 0): Fraction(1, 3)}
    assert mixture == {(i, j): Fraction(2 - j, 9) for i in range(3) for j in (0, 1)}


def test_missing_scores_and_dependent_assignment():
    # The alternative assignment leaves both choices empty. Independent coins
    # would incorrectly give positive mass to choosing group 2's real program.
    rule, mixture = probabilities([(-1, 5), (2, -1)], (1, 0), 2)
    assert rule == {(0, 1): 1}
    assert mixture == {(0, 1): Fraction(1, 2), (0, 0): Fraction(1, 4), (1, 1): Fraction(1, 4)}


@pytest.mark.parametrize("arm", [0, 1])
def test_constant_route_and_single_search(arm):
    rule, random = probabilities([(0, 1), (-1, 4)], [arm, arm], 1)
    assert rule == random == {(0, arm): Fraction(1, 2), (1, arm): Fraction(1, 2)}


@pytest.mark.parametrize("bits,k", [([0], 2), ([2], 1), ([0], 0), ([], 1)])
def test_bad_route_or_pool_size(bits, k):
    with pytest.raises(ValueError):
        probabilities([(1, 2)], bits, k)
