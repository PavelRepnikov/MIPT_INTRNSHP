"""Calibrate against the conditional panel target, independent of any new searches."""

import numpy as np
import pytest
from scipy import stats

from quartet import calibrate


def test_repeated_layouts_keep_the_panel_target_and_count_small_intervals():
    rng = np.random.default_rng(42)
    pool = rng.integers(-10, 11, size=(33, 9))
    pool[:, 0] += 90
    rows = rng.integers(len(pool), size=(100, 12))
    cols = rng.integers(pool.shape[1], size=(100, 8))
    exposure = np.arange(33) < 2
    measured = calibrate.simulate(pool, rows, cols, exposure)
    covered = precise = both = seen = 0
    for draws, scenes in zip(rows, cols, strict=True):
        frame = pool[:, scenes].mean(axis=1) * 100 / 144
        estimate = stats.ttest_1samp(frame[draws], frame.mean())
        lo, hi = estimate.confidence_interval()
        covered += int(estimate.pvalue >= 0.05)
        precise += int(hi - lo <= 2)
        both += int(hi - lo <= 2 and lo <= frame.mean() <= hi)
        seen += int(any(i < 2 for i in draws))
    assert measured["covers_panel_target"] == covered
    assert measured["half_width_at_most_one"] == precise
    assert measured["precise_and_covers"] == both
    assert measured["extra_weight_17W_or_38E"]["experiments"] == seen
    assert measured["defined"] == 100


def test_constant_experiment_has_no_interval():
    m = calibrate.simulate(np.ones((4, 5), int), np.array([[2, 1]]), np.array([[0, 1, 2]]))
    assert m["undefined"] == 1 and not m["defined"] and not m["covers_panel_target"]
    assert m["median_half_width_pp"] is None
    with pytest.raises(ValueError):
        calibrate.simulate(np.ones((4, 5), int), np.array([[2]]), np.array([[0, 1, 2]]))


def test_historical_populations_and_reproducibility():
    saved = calibrate.json.loads(calibrate.OUT.read_text())
    assert saved == calibrate.calculate(calibrate.plan_search.HERE)
    for result in saved["scenarios"].values():
        assert abs(result["analytic_sd_pp"] - result["sd_pp"]) < 0.02
        assert result["defined"] + result["undefined"] == saved["draws"]
        assert (
            sum(result[key + "_panel_target"] for key in ("below", "above", "covers"))
            == result["defined"]
        )
