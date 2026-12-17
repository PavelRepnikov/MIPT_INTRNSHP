"""Calibrate small-sample intervals against the known historical quartet population.

This calculation reads only the earlier pilot, even when the new journals exist.
"""

import argparse
import json
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.stats import t as student

from wrist import check, deployment_results, plan_search

SEED = 2026121704
TRIALS = 50_000
BLOCKS = 12
LAYOUTS = 86
OUT = Path(__file__).with_name("calibration") / "summary.json"


def old_pool(root):
    folder = root / "deployment"
    plan, _ = check.load(folder / "plan.json")
    outcomes, lost = deployment_results.outcomes(plan, check.read(folder / "results/trials.csv"))
    check.require(len(plan["scenes"]) == 128 and not any(lost.values()), "historical panel")
    records = {(r["rep"], r["arm"]): r for r in plan["probabilities"]}
    pairs = [[records[i, k] for k in ("fresh", "wrist")] for i in range(1, 41)]
    values = np.array([[outcomes[r["policy"]] for r in pair] for pair in pairs], dtype=np.int16)
    scores = np.array([[r["score"] for r in pair] for pair in pairs])
    edits = np.array([r["route"] == "wrist" for _, r in pairs])
    indices = np.array(list(combinations(range(40), 4)))
    omitted = ~np.isin(indices + 1, [17, 38]).any(axis=1)
    rule, matched, fresh = plan_search.decisions(scores[indices], edits[indices])
    for key, other in (("local", matched), ("fresh", fresh)):
        full = plan_search.contrasts(values, indices, rule - other)
        # Did either previously identified source receive more deployment mass?
        # 17 W is the edit result, 38 E the fresh result.
        exposure = ((indices == 16) & (rule[:, :, 1] > other[:, :, 1])) | (
            (indices == 37) & (rule[:, :, 0] > other[:, :, 0])
        )
        yield key, full, exposure.any(axis=1)
        yield key + "_omit_17_38", full[omitted], None


def simulate(delta, rows, cols, exposure=None):
    """Use one panel per simulated experiment. Its population mean is known exactly."""
    n, b = rows.shape
    scale = 100 / plan_search.UNITS
    if b < 2 or cols.ndim != 2 or len(cols) != n or not cols.shape[1]:
        raise ValueError("Invalid trial dimensions")
    sums = np.empty((n, b), dtype=np.int64)
    for i in range(0, n, 512):
        sl = slice(i, i + 512)
        sums[sl] = delta[rows[sl, :, None], cols[sl, None, :]].sum(axis=-1)
    batch = sums * (scale / cols.shape[1])
    estimate = batch.mean(axis=1)
    fixed = np.ptp(sums, axis=1) == 0
    half = student.ppf(0.975, b - 1) * batch.std(axis=1, ddof=1) / np.sqrt(b)
    available = ~fixed
    precise = available & (half <= 1)
    target = delta.mean(axis=0)[cols].mean(axis=1) * scale
    contains = np.abs(estimate - target) <= half
    lower = estimate - half
    upper = estimate + half
    base = float(delta.mean() * scale)
    result = {
        "quartets": len(delta),
        "target_pp": base,
        "mean_pp": float(estimate.mean()),
        "sd_pp": float(estimate.std(ddof=1)) if n > 1 else None,
        "central_95_pp": np.quantile(estimate, [0.025, 0.975]).tolist(),
        "defined": int(available.sum()),
        "undefined": int(fixed.sum()),
        "covers_panel_target": int((available & contains).sum()),
        "below_panel_target": int((available & (upper < target)).sum()),
        "above_panel_target": int((available & (lower > target)).sum()),
        "half_width_at_most_one": int(precise.sum()),
        "precise_and_covers": int((precise & contains).sum()),
        "median_half_width_pp": float(np.median(half[available])) if available.any() else None,
        "excludes_zero_above": int((available & (lower > 0)).sum()),
        "excludes_one_above": int((available & (lower > 1)).sum()),
        "excludes_one_below": int((available & (upper < 1)).sum()),
        "negative_estimate": int((estimate < 0).sum()),
    }

    if exposure is not None:
        any_exposure = exposure[rows].any(axis=1)
        result["extra_weight_17W_or_38E"] = {
            "population_quartets": int(exposure.sum()),
            "experiments": int(any_exposure.sum()),
            "available": int((available & any_exposure).sum()),
            "covers": int((available & contains & any_exposure).sum()),
            "narrow": int((precise & any_exposure).sum()),
        }
    return result


def calculate(root):
    earlier = json.loads((root / "planning/summary.json").read_text())["contrasts"]
    rng = np.random.default_rng(SEED)
    columns = rng.integers(128, size=(TRIALS, LAYOUTS))
    samples = {}
    results = {}
    for name, pool, exposure in old_pool(root):
        if len(pool) not in samples:
            samples[len(pool)] = rng.integers(len(pool), size=(TRIALS, BLOCKS))
        expected = earlier[name]
        check.require(plan_search.decompose(pool) == expected, "historical weights")
        result = simulate(pool, samples[len(pool)], columns, exposure=exposure)
        result["analytic_sd_pp"] = plan_search.spread(expected, BLOCKS, LAYOUTS)["sd_pp"]
        results[name] = result
    return {
        "draws": TRIALS,
        "seed": SEED,
        "groups": BLOCKS,
        "layouts": LAYOUTS,
        "scenarios": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = calculate(plan_search.HERE)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x") as stream:
            stream.write(json.dumps(data, indent=2, allow_nan=False) + "\n")
    elif data != json.loads(OUT.read_text()):
        raise ValueError("Different calibration estimates")
    print("Historical simulations", data["draws"], "per scenario")


if __name__ == "__main__":
    main()
