"""Inference on matched repetitions. Inputs and outputs are in percentage points."""

import numpy as np
from scipy.stats import t


def interval(samples):
    """Last axis indexes independent blocks. Also used verbatim for the power simulation."""
    x = np.asarray(samples, dtype=np.float64)
    n = x.shape[-1]
    if not n or not np.isfinite(x).all() or np.max(np.abs(x)) > 100 + 1e-8:
        raise ValueError("Expected bounded percentage point differences")
    avg = x.mean(axis=-1)
    fixed = np.ptp(x, axis=-1) < 1e-12
    if n == 1:
        return avg, np.full_like(avg, -100), np.full_like(avg, 100), fixed
    delta = t.ppf(0.975, n - 1) * x.std(ddof=1, axis=-1) / np.sqrt(n)
    return (
        avg,
        np.where(fixed, -100.0, np.maximum(-100.0, avg - delta)),
        np.where(fixed, 100.0, np.minimum(100.0, avg + delta)),
        fixed,
    )


def band(x, axis=0):
    return np.percentile(x, [2.5, 97.5], axis=axis, method="linear")


def resample(rng, n, draws, strata=None):
    """Counts for whole-block resampling or for matched, within-shape resampling."""
    labels = np.zeros(n, dtype=int) if strata is None else np.asarray(strata)
    if labels.shape != (n,):
        raise ValueError("Stratum count must match the layout count")
    result = np.empty((draws, n), dtype=np.int64)
    for label in np.unique(labels):
        members = np.flatnonzero(labels == label)
        m = len(members)
        result[:, members] = rng.multinomial(m, np.full(m, 1 / m), size=draws)
    return result


def estimate(values, block_counts, *, crossed=None):
    avg, lo, hi, fixed = interval(values)
    # A range-only sensitivity bound, conditional on independent matched blocks.
    radius = 200 * np.sqrt(np.log(40) / (2 * len(values)))
    result = {
        "n": len(values),
        "effect_pp": float(avg),
        "blocks_pp": values.tolist(),
        "paired_95_pp": [float(lo), float(hi)],
        "hoeffding_95_pp": np.clip([avg - radius, avg + radius], -100, 100).tolist(),
        "constant": bool(fixed),
        "bootstrap_95_pp": band(block_counts @ values / len(values)).tolist(),
        "leave_one_out_pp": (
            ((values.sum() - values) / (len(values) - 1)).tolist() if len(values) > 1 else []
        ),
        "wins": int(np.sum(values > 1e-12)),
        "ties": int(np.sum(np.abs(values) <= 1e-12)),
        "losses": int(np.sum(values < -1e-12)),
    }
    if crossed is not None:
        result["crossed_95_pp"] = band(crossed).tolist()
    return result
