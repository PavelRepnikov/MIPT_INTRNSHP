"""Reproduce the development summaries, budget comparison and planning simulations."""

import argparse
import csv
import json
import tempfile
from pathlib import Path

import numpy as np

from . import design, estimates, pilots

SEED = 2026121410
TRIALS = 20_000
BOOT_TRIALS = 2_000
SENSITIVITY_DRAWS = 2_000
ARTIFACTS = design.HERE / "planning"
# Search-level divergence probabilities and the mean size of a net change if active.
CASES = {
    "rare_peg": (1 / 6, 0, 0.6),
    "variable": (1 / 3, 1 / 6, 0.5),
    "moderate": (0.5, 0.25, 0.2),
    "frequent": (0.8, 0.8, 0.1),
}


def sample(rng, shape, case, gain, development):
    """Simulate paired differences on two 100-layout tasks. Each row is a whole study."""
    if case == "collapse":
        return np.zeros(shape), 0.0
    if case == "snapshot":
        # A stress test based on different budgets, not a C vs B effect estimate.
        peg = np.asarray(development["final_minus_five"]["differences_pp"])
        return rng.choice(peg, size=shape) / 2, float(peg.mean() / 2)
    if case == "skew_null":
        active = rng.random(shape) < 0.5
        win = rng.random(shape) < 0.1
        # Mean zero despite much larger gains than losses. Kits always ties.
        size = rng.binomial(100, np.where(win, 0.6, 0.6 / 9))
        return active * np.where(win, size, -size) / 2, 0.0

    q_peg, q_kit, size = CASES[case]
    p = 0.5 * (1 + gain / (50 * size * (q_peg + q_kit)))
    if not 0 <= p <= 1:
        raise ValueError("Infeasible mean under this divergence model")
    values = np.zeros(shape)
    for q in (q_peg, q_kit):
        if q:
            active = rng.random(shape) < q
            sign = np.where(rng.random(shape) < p, 1, -1)
            values += active * sign * rng.binomial(100, size, size=shape) / 2
    return values, gain


def _fraction(values):
    return round(float(np.mean(values)), 6)


def evaluate(x, truth, boot_rng):
    avg, lo, hi, fixed = estimates.interval(x)
    summary = {
        "target_pp": round(truth, 6),
        "mean_pp": round(float(avg.mean()), 6),
        "block_sd_pp": round(float(x.std()), 6),
        "zero_block": _fraction(x == 0),
        "constant_study": _fraction(fixed),
        "reject_either": _fraction((lo > 0) | (hi < 0)),
        "detect_positive": _fraction(lo > 0),
        "cover": _fraction((lo <= truth) & (hi >= truth)),
        "covers_useful_gain": _fraction((lo <= design.USEFUL_PP) & (hi >= design.USEFUL_PP)),
    }
    # Estimate percentile coverage over a smaller subset, with fresh bootstrap
    # weights for every simulated experiment. No individual episodes are sampled.
    k, n = min(len(x), BOOT_TRIALS), x.shape[1]
    chunks = []
    for group in np.array_split(x[:k], max(1, k // 40)):
        indices = boot_rng.integers(n, size=(len(group), SENSITIVITY_DRAWS, n), dtype=np.uint8)
        draws = np.take_along_axis(group[:, None, :], indices, axis=2).mean(axis=-1)
        chunks.append(estimates.band(draws, axis=1))
    low, high = np.hstack(chunks)
    summary.update(
        boot_cover=_fraction((low <= truth) & (high >= truth)),
        boot_positive=_fraction(low > 0),
        boot_reject_either=_fraction((low > 0) | (high < 0)),
    )
    return summary


def simulate(development):
    sizes = [
        design.allocation(50, range(10, 51, 10))[design.PRIMARY[0]],
        design.allocation(10, (5, 10))[design.PRIMARY[0]],
        60,
        120,
    ]
    scenarios = [(case, gain) for case in CASES for gain in (0, 2.5, design.USEFUL_PP)]
    scenarios.extend((s, 0) for s in ("collapse", "skew_null", "snapshot"))
    for i, (case, gain) in enumerate(scenarios):
        for n in sizes:
            rng = np.random.default_rng([SEED, n, i])
            x, truth = sample(rng, (TRIALS, n), case, gain, development)
            boot_rng = np.random.default_rng([SEED, n, i, 1])
            yield {"case": case, "repetitions": n, **evaluate(x, truth, boot_rng)}


def write(output):
    from .plots import planning

    output.mkdir(parents=True)
    data = pilots.development()
    rates = pilots.throughput()
    settings = {
        "seed": SEED,
        "studies": TRIALS,
        "bootstrap_studies": BOOT_TRIALS,
        "bootstrap_draws_per_study": SENSITIVITY_DRAWS,
        "divergence_peg_kit_and_size": CASES,
        "useful_pp": design.USEFUL_PP,
        "development": data,
        "timings": rates,
        "budget": pilots.scenarios(rates),
    }
    (output / "planning.json").write_text(json.dumps(settings, indent=2, allow_nan=False) + "\n")
    rows = list(simulate(data))
    with (output / "power.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    planning(rows, output / "sensitivity.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write to a new directory instead of checking")
    args = parser.parse_args()
    if args.output:
        write(args.output)
        return
    with tempfile.TemporaryDirectory() as work:
        out = Path(work) / "check"
        write(out)
        for file in out.iterdir():
            if file.read_bytes() != (ARTIFACTS / file.name).read_bytes():
                raise ValueError(f"Planning evidence differs in {file.name}")
    print("Planning inputs, budgets and power calculations agree.")


if __name__ == "__main__":
    main()
