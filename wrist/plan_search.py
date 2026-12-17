"""Explore the cost and precision of a future paired study using recorded peg programs."""

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import comb, sqrt
from pathlib import Path

import numpy as np

from . import deployment_results
from .check import read, require

HERE = Path(__file__).resolve().parent
# Four validation scores, up to 6 permutations of the observed edit quota.
# 144 is divisible by C(4,m) times any possible tie size.
UNITS = 144
MAX_REQUESTS, MAX_POSITIONS = 960, 19_800


def distribution(rows, outcomes, k, rule):
    """Probability that one deployed program achieved each win count on the fixed panel."""
    mass = Counter()
    for r in rows:
        prob = Fraction(r[f"chosen_{k}"].get(rule, 0))
        require(prob >= 0, "negative selection probability")
        if prob:
            mass[sum(outcomes[r["policy"]])] += prob
    require(sum(mass.values()) == 1, "deployment probability")
    levels = sorted(mass)
    return {
        "win_count_mass": {str(v): str(mass[v]) for v in levels},
        "median_wins": next(
            v for v in levels if sum(p for j, p in mass.items() if j <= v) >= Fraction(1, 2)
        ),
        "zero_percent": float(100 * mass[0]),
        "rate": float(100 * sum(v * p for v, p in mass.items()) / len(outcomes[None])),
    }


def decisions(scores, edits):
    """Exact validation winner weights per quartet for rule, local permutation and fresh."""
    n = len(scores)
    require(scores.shape == (n, 4, 2) and edits.shape == (n, 4), "four paired continuations")
    require(edits.dtype == bool, "boolean edit choices")
    rule, matched, fresh = (np.zeros_like(scores, dtype=np.int16) for _ in range(3))
    quota = edits.sum(axis=1)
    for bits in product(range(2), repeat=4):
        values = scores[:, np.arange(4), bits]
        top = values == values.max(axis=1, keepdims=True)
        share = (UNITS // top.sum(axis=1, keepdims=True)) * top
        # The same assignment can appear in the observed and the comparison method.
        count = sum(bits)
        rule[:, np.arange(4), bits] += share * (edits == bits).all(axis=1, keepdims=True)
        matched[:, np.arange(4), bits] += (share // comb(4, count)) * (quota == count)[:, None]
        if count == 0:
            fresh[:, :, 0] = share
    for weights in (rule, matched, fresh):
        require((weights.sum(axis=(1, 2)) == UNITS).all(), "quartet weights")
    return rule, matched, fresh


def contrasts(values, groups, weights):
    """Use small blocks to avoid materializing every quartet's eight full trajectories."""
    result = np.empty((len(groups), values.shape[-1]), dtype=np.int16)
    for start in range(0, len(groups), 1024):
        block = slice(start, start + 1024)
        result[block] = np.einsum("ijk,ijkl->il", weights[block], values[groups[block]])
    return result


def decompose(delta):
    """Exact population mean squares of the finite quartet by start matrix."""
    require(delta.ndim == 2 and delta.size > 0 and delta.dtype.kind == "i", "integer panel")
    require(delta.min() >= -UNITS and delta.max() <= UNITS, "bounded contrast")
    m, n = delta.shape
    rows = delta.sum(axis=1, dtype=np.int64)
    cols = delta.sum(axis=0, dtype=np.int64)
    average = Fraction(int(rows.sum()) * 100, m * n * UNITS)

    def variance(squares, size):
        return Fraction(int(squares) * 10000, size * UNITS**2) - average**2

    vr = variance(rows @ rows, m * n**2)
    vc = variance(cols @ cols, n * m**2)
    total = variance(np.einsum("ij,ij->", delta, delta, dtype=np.int64), m * n)
    residual = total - vr - vc
    require(min(vr, vc, residual) >= 0, "variance components")
    return {
        "quartets": m,
        "starts": n,
        "effect_pp": float(average),
        "positive": int((rows > 0).sum()),
        "tied": int((rows == 0).sum()),
        "negative": int((rows < 0).sum()),
        "components": {"quartet": float(vr), "start": float(vc), "interaction": float(residual)},
    }


def cost(blocks, starts):
    if any(type(x) is not int or x <= 0 for x in (blocks, starts)):
        raise ValueError("Use positive integer counts of quartets and starts")
    # Two ten-slot continuations with the first three replies shared, across four seeds.
    pairs = 4 * blocks
    return {
        "quartets": blocks,
        "starts": starts,
        "founder_sets": pairs,
        "max_requests": 17 * pairs,
        "charged_slots": 20 * pairs,
        "search": 160 * pairs,
        "validation": 80 * pairs,
        "assessment": 2 * pairs * starts,
        "total": 2 * pairs * (120 + starts),
    }


def spread(stats, blocks, starts):
    cost(blocks, starts)
    v = stats["components"]
    search = v["quartet"] / blocks
    total = search + v["start"] / starts + v["interaction"] / (blocks * starts)
    return {"sd_pp": sqrt(total), "quartet_percent": 100 * search / total if total else 0}


def analyze(root):
    folder = root / "deployment"
    plan = json.loads((folder / "plan.json").read_text())
    outcomes, lost = deployment_results.outcomes(plan, read(folder / "results/trials.csv"))
    require(len(plan["scenes"]) == 128 and not any(lost.values()), "complete transfer panel")
    rows = plan["probabilities"]
    risk = {
        f"{rule}_{k}": distribution(rows, outcomes, k, rule)
        for k in (1, 4)
        for rule in (
            "wrist_rule",
            "wrist_random",
            "fresh",
            "wrist",
            "phase_rule",
            "phase_random",
            "phase",
        )
    }
    for group in json.loads((folder / "results/summary.json").read_text())["budgets"]:
        for name, method in group["methods"].items():
            stats = risk[f"{name}_{group['searches']}"]
            require(abs(stats["rate"] - method["rate"]) < 1e-12, "marginal transfer rate")
    branches = ("fresh", "wrist")
    lookup = {(r["rep"], r["arm"]): r for r in rows}
    pairs = [[lookup[i, arm] for arm in branches] for i in range(1, 41)]
    values = np.array([[outcomes[r["policy"]] for r in pair] for pair in pairs], dtype=np.int16)
    scores = np.array([[r["score"] for r in pair] for pair in pairs])
    edits = np.array([r["route"] == "wrist" for _, r in pairs])
    require(edits.sum() == 23, "founder choices")
    indices = np.array(list(combinations(range(40), 4)))
    observed, matched, fresh = decisions(scores[indices], edits[indices])
    # The earlier sensitivity removed these two entire generation groups.
    omit = ~np.isin(indices + 1, [17, 38]).any(axis=1)
    results = {}
    for name, other in (("local", matched), ("fresh", fresh)):
        delta = contrasts(values, indices, observed - other)
        for key, subset in ((name, delta), (name + "_omit_17_38", delta[omit])):
            results[key] = decompose(subset)
    require(
        abs(
            results["fresh"]["effect_pp"] - (risk["wrist_rule_4"]["rate"] - risk["fresh_4"]["rate"])
        )
        < 1e-12,
        "quartet rate",
    )
    return {
        "choices": risk,
        "contrasts": results,
        "budgets": options(results),
    }


def scenario(contrasts, blocks, starts):
    return {
        **cost(blocks, starts),
        "estimates": {name: spread(stats, blocks, starts) for name, stats in contrasts.items()},
    }


def options(results):
    """Minimum attainable spread per scenario under the two previous resource ceilings."""
    plans = []
    for b in range(1, MAX_REQUESTS // cost(1, 1)["max_requests"] + 1):
        # Spending all whole assessment panels weakly reduces every modeled variance.
        n = MAX_POSITIONS // (8 * b) - 120
        if n > 0:
            plans.append(scenario(results, b, n))
    best = {k: min(r["estimates"][k]["sd_pp"] for r in plans) for k in results}
    for r in plans:
        ratios = [r["estimates"][k]["sd_pp"] / m if m else 1.0 for k, m in best.items()]
        r["worst_excess_percent"] = 100 * (max(ratios) - 1)
    return plans


def verify(root):
    saved = json.loads((root / "planning/summary.json").read_text())
    require(saved == analyze(root), "future sampling calculation")
    return len(saved["budgets"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    option = parser.add_mutually_exclusive_group()
    option.add_argument("--out", type=Path, help="write to a new file")
    option.add_argument("--budget", nargs=2, type=int, metavar=("QUARTETS", "STARTS"))
    args = parser.parse_args()
    if args.out:
        text = json.dumps(analyze(HERE), indent=2, allow_nan=False)
        with args.out.open("x") as f:
            f.write(text + "\n")
    elif args.budget:
        print(json.dumps(scenario(analyze(HERE)["contrasts"], *args.budget), indent=2))
    else:
        print(f"Verified {verify(HERE)} proposed budgets against the fixed transfer panel.")


if __name__ == "__main__":
    main()
