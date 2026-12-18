import pytest

from guard import independent, metrics, planning


@pytest.mark.parametrize(
    "totals",
    [
        [0] * 24,
        [1] * 24,
        [1, -1],
        [0, 2, 1, -1, 2, -3, 0, 9],
        [0, -3, 1, 1, 1, 1],
        [9, -4, 3, -2, 7, 5, -11],
    ],
)
def test_zero_weight_and_ties_are_expanded(totals):
    tail, n = independent.assignments(totals)
    assert n == 2 ** len(totals)
    assert tail / n == metrics.exact(totals)["p"]


@pytest.mark.parametrize("draws", [25, 127, 263, 1047])
def test_frequency_and_direct_resampling_agree_at_different_batch_sizes(draws):
    rows = [[1, 0, 0, -1], [0, 1, 0, 0], [-1, 0, 0, 0], [1, 1, 0, 0], [0, 0, 1, 0]]
    groups = ["a", "c", "b", "a", "b"]
    seed = planning.SEEDS["bootstrap"]
    assert independent.interval(rows, groups, seed, draws) == pytest.approx(
        metrics.interval(rows, groups, draws)
    )
    assert independent.interval([[0, 0]], ["a"], seed, draws) is None
