"""What changes when only the partition of a fixed search pool changes?"""

import argparse
import json
from fractions import Fraction
from itertools import combinations
from math import comb, sqrt
from pathlib import Path

import numpy as np

from wrist import plan_search

from . import calibrate, recount
from .recount import require

HERE = Path(__file__).resolve().parent


def disjoint_sum(n, groups, values):
    """Sum x_A x_B over ordered, disjoint pairs of groups by inclusion and exclusion.

    Squaring each subtotal for a fixed subset S counts pairs containing S.
    A pair with r shared elements therefore receives weight (1 - 1)**r.
    """
    total = sum(values.tolist()) ** 2
    squares = sum(x * x for x in values.tolist())
    for k in range(1, 4):
        sums = np.zeros([n] * k, dtype=np.int64)
        for cols in combinations(range(4), k):
            np.add.at(sums, tuple(groups[:, j] for j in cols), values)
        total += (-1) ** k * sum(x * x for x in sums.ravel().tolist())
    return total + squares


def moments(n, groups, totals, layouts):
    """Keep win differences in integer units until computing percentages."""
    m, b = comb(n, 4), n // 4
    require(
        n == 4 * b and b >= 2 and groups.shape == (m, 4) and totals.shape == (m,),
        "set of groups",
    )
    scale = plan_search.UNITS * layouts
    require(
        totals.dtype.kind == "i"
        and abs(totals).max() <= scale
        and m * scale <= np.iinfo(np.int64).max,
        "integer score range",
    )
    values = totals.tolist()
    mu = Fraction(sum(values), m)
    var = Fraction(sum(x * x for x in values), m) - mu**2
    cov = Fraction(disjoint_sum(n, groups, totals), m * comb(n - 4, 4)) - mu**2
    partition = (var + (b - 1) * cov) / b
    require(min(var, partition) >= 0, "negative variance")
    percent = Fraction(100, scale)
    return {
        "founder_sets": n,
        "layouts": layouts,
        "disjoint_groups": b,
        "possible_groups": m,
        "positive": int((totals > 0).sum()),
        "zero": int((totals == 0).sum()),
        "negative": int((totals < 0).sum()),
        "mean_pp": float(percent * mu),
        "partition_sd_pp": sqrt(partition * percent**2),
        "mean_fraction": str(percent * mu),
        "group_variance_pp2": str(percent**2 * var),
        "disjoint_covariance_pp2": str(percent**2 * cov),
        "partition_variance_pp2": str(percent**2 * partition),
    }


def replication(flat, stats):
    n = 4 * stats["quartets"]
    jobs = {(int(j["rep"]), j["arm"]): j for j in flat["runs"]}
    pairs = [[jobs[i, k] for k in recount.ARMS] for i in range(1, n + 1)]
    require(all(int(a["route"]) + int(b["route"]) == 1 for a, b in pairs), "paired route")
    edits = np.array([b["route"] == "1" for _, b in pairs])
    scores = np.array([[int(r["score"]) for r in pair] for pair in pairs])
    wins = np.array([[int(r["wins"]) for r in pair] for pair in pairs])
    groups = np.array(list(combinations(range(n), 4)))
    indices = np.flatnonzero((groups[:, 0] % 4 == 0) & (groups[:, 3] - groups[:, 0] == 3))
    require(np.array_equal(groups[indices].ravel(), np.arange(n)), "original groups")
    rule, matched, fresh = plan_search.decisions(scores[groups], edits[groups])
    result = {}
    for key, reference in (("primary", matched), ("secondary", fresh)):
        totals = ((rule - reference) * wins[groups]).sum(axis=(1, 2))
        expected = stats["contrasts"][key]["group_pp"]
        actual = totals[indices] * 100 / (plan_search.UNITS * stats["layouts"])
        require(np.allclose(actual, expected, rtol=0, atol=1e-12), "registered partition")
        result[key] = moments(n, groups, totals, stats["layouts"])
    return result


def calculate(root):
    flat, stats, _ = recount.load(root / "results")
    result = {"replication": replication(flat, stats), "earlier": {}}
    previous = root.parent / "wrist"
    saved = json.loads((previous / "planning/summary.json").read_text())["contrasts"]
    indices = np.array(list(combinations(range(40), 4)))
    for key, outcomes, _ in calibrate.old_pool(previous):
        if key in ("local", "fresh"):
            table = moments(40, indices, outcomes.sum(axis=1), outcomes.shape[-1])
            require(
                table["mean_pp"] == saved[key]["effect_pp"]
                and table["positive"] == saved[key]["positive"]
                and table["zero"] == saved[key]["tied"]
                and table["negative"] == saved[key]["negative"],
                "earlier estimate",
            )
            result["earlier"]["primary" if key == "local" else "secondary"] = table
    return result


def verify(root):
    result = calculate(root)
    require(json.loads((root / "regroup.json").read_text()) == result, "group moments")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write:
        data = calculate(HERE)
        with (HERE / "regroup.json").open("x") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
    else:
        data = verify(HERE)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
