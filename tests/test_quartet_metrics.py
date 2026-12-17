"""Known outcomes, independent tie arithmetic, uncertainty and sensitivity."""

import math
from itertools import product

import numpy as np
import pytest

from quartet import decisions, metrics, protocol


def group(scores=None, bits=(1, 0, 0, 0)):
    if scores is None:
        scores = [0] * 8
    return {"scores": scores, "methods": decisions.weights(scores, list(bits), [0] * 4)}


def test_only_one_good_branch_and_all_validation_ties():
    groups = [group()] * 2
    wins = np.zeros((2, 8, 6), int)
    wins[:, 1, :] = 1
    result = metrics.summarize(groups, wins, 0 * wins)
    rule = result["methods"]["rule"]
    assert rule["rate_percent"] == rule["single_percent"] == 25
    assert rule["hindsight_percent"] == 100
    assert rule["deployed"]["at_least_one_percent"] == 25
    assert rule["deployed"]["median_wins"] == 0
    assert rule["any_candidate"]["at_least_five_percent"] == 100
    assert result["methods"]["matched"]["rate_percent"] == 6.25
    primary = result["contrasts"]["primary"]
    assert primary["effect_pp"] == primary["before_selection_pp"] == 18.75
    assert primary["selection_change_pp"] == 0
    assert primary["student_95_pp"] is None
    assert primary["bootstrap_95_pp"] == primary["crossed_95_pp"] == [18.75] * 2
    assert primary["two_group_range_pp"] is None
    assert result["contrasts"]["secondary"]["effect_pp"] == 25
    assert result["contrasts"]["other_primary"]["effect_pp"] == 0
    dist = result["allocation_distribution"]
    assert dist["beat"] == 0 and dist["tie"] == 1 and dist["tie_or_beat_fraction"] == 1 / 16


def test_exact_convolution_matches_full_enumeration():
    rng = np.random.default_rng(358)
    groups = [
        group(rng.integers(3, size=8).tolist(), bits)
        for bits in [(1, 1, 1, 1), (0, 1, 0, 1), (1, 0, 0, 0), (1, 1, 0, 1), (0, 0, 0, 0)]
    ]
    wins = rng.integers(2, size=(5, 8, 86))
    stats = metrics.summarize(groups, wins, np.zeros_like(wins))
    dist = stats["allocation_distribution"]
    pools = []
    for g, values in zip(groups, wins.sum(axis=2), strict=True):
        values_by_assignment = []
        for bits in g["methods"]["matched"]["assignments"]:
            idx = 2 * np.arange(4) + bits
            val = np.array(g["scores"])[idx]
            values_by_assignment.append(round(144 * values[idx[val == val.max()]].mean()))
        pools.append(values_by_assignment)
    full = np.array([sum(pattern) for pattern in product(*pools)])
    assert dist["combinations"] == len(full) == 6 * 4 * 4
    assert dist["tie_or_beat_fraction"] == np.mean(full >= dist["observed_units"])
    assert full.mean() * 100 / (144 * 86 * 5) == pytest.approx(
        stats["methods"]["matched"]["rate_percent"]
    )


def test_one_big_score_and_three_zeros_leave_out_and_selection():
    groups = [group([0, 2] + [0] * 6)] * 4
    wins = np.zeros((4, 8, 6), bool)
    wins[0, 1, :3] = True
    stats = metrics.summarize(groups, wins, np.zeros_like(wins))
    effect = stats["contrasts"]["secondary"]
    assert effect["effect_pp"] == 12.5 and effect["before_selection_pp"] == 3.125
    assert effect["selection_change_pp"] == 9.375
    assert effect["group_pp"] == [50, 0, 0, 0] and effect["sample_sd_pp"] == 25
    assert effect["student_half_width_pp"] == pytest.approx(3.182446305 * 12.5)
    assert effect["one_group_range_pp"] == pytest.approx([0, 50 / 3])
    assert effect["two_group_range_pp"] == [0, 25]
    assert effect["one_layout_range_pp"] == [10, 15]
    assert (effect["positive"], effect["zero"], effect["negative"]) == (1, 3, 0)
    assert stats["contrasts"]["primary"]["effect_pp"] == pytest.approx(12.5 * 0.75)


def test_matched_resampling_reuses_common_columns_and_keeps_real_group_size():
    rng = np.random.default_rng(protocol.BOOT_SEED)
    values = np.arange(12 * 86).reshape(12, 86) % 41 - 11
    rows = rng.integers(12, size=(10000, 12))
    cols = rng.integers(86, size=(10000, 86))
    block = np.array([values[i].mean() for i in rows]) * 100 / 144
    crossed = (
        np.array([values[i][:, j].mean() for i, j in zip(rows, cols, strict=True)]) * 100 / 144
    )
    out = metrics.estimate(values, metrics.resamples(12, 86), np.array([0]))
    assert out["bootstrap_95_pp"] == pytest.approx(np.percentile(block, [2.5, 97.5]))
    assert out["crossed_95_pp"] == pytest.approx(np.percentile(crossed, [2.5, 97.5]))
    r = 200 * math.sqrt(math.log(40) / 24)
    assert out["hoeffding_95_pp"] == pytest.approx([out["effect_pp"] - r, out["effect_pp"] + r])


def test_interrupted_assessment_net_signed_weights_not_unselected_empty_programs():
    wins = np.zeros((1, 8, 10), int)
    missed = np.zeros_like(wins)
    missed[0, 0, :2] = 1
    missed[0, 1, 0] = 1
    missed[0, 2, :3] = 1
    comparison = metrics.summarize([group()], wins, missed)["contrasts"]["secondary"]
    assert comparison["interruption_bounds_pp"] == [-5, 2.5]
    assert comparison["effect_pp"] == 0
    wins[0, 0, 0] = 1
    with pytest.raises(ValueError, match="distinct binary"):
        metrics.summarize([group()], wins, missed)
