from fractions import Fraction
from itertools import combinations
from statistics import mean, pvariance

import numpy as np
import pytest

from quartet import regroup


def partitions(ids):
    if not ids:
        yield ()
        return
    for others in combinations(ids[1:], 3):
        first = (ids[0], *others)
        for rest in partitions([i for i in ids if i not in first]):
            yield first, *rest


@pytest.mark.parametrize("n", [8, 12])
def test_exact_partition_moments(n):
    rng = np.random.default_rng(42)
    groups = list(combinations(range(n), 4))
    totals = rng.integers(-144, 145, size=len(groups))
    lookup = {group: Fraction(int(x) * 100, 144) for group, x in zip(groups, totals, strict=True)}
    means = [mean(lookup[g] for g in p) for p in partitions(list(range(n)))]
    assert len(means) == {8: 35, 12: 5775}[n]
    actual = regroup.moments(n, np.array(groups), totals, 1)
    assert Fraction(actual["mean_fraction"]) == mean(means)
    assert Fraction(actual["partition_variance_pp2"]) == pvariance(means)
    assert Fraction(actual["group_variance_pp2"]) == pvariance(lookup.values())


def test_additive_values_do_not_depend_on_grouping():
    groups = np.array(list(combinations(range(12), 4)))
    totals = groups.sum(axis=1)
    result = regroup.moments(12, groups, totals, 1)
    assert Fraction(result["group_variance_pp2"]) > 0
    assert Fraction(result["disjoint_covariance_pp2"]) < 0
    assert result["partition_sd_pp"] == 0
