"""Independently enumerate every four-search pool and every branch pattern.

Standard library only. Does not import the scheduler or its probability code.
"""

import csv
import json
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import comb, lcm, perm
from pathlib import Path


def require(condition, label):
    if not condition:
        raise ValueError(f"Mismatch in {label}")


def probabilities(scores, edits, k):
    """Count ties in integer units. Sampling without replacement fixes edit frequency."""
    n = len(scores)
    require(1 <= k <= n and len(edits) == n and all(len(row) == 2 for row in scores), "pool")
    require(all(b in (0, 1) for b in edits), "route")
    units = lcm(*range(1, k + 1))
    m = sum(edits)
    # A specific ordered pattern containing e edits can be drawn in this many ways.
    patterns = []
    for bits in product(range(2), repeat=k):
        e = sum(bits)
        ways = perm(m, e) * perm(n - m, k - e)
        if ways:
            patterns.append((bits, ways))
    fixed, random = Counter(), Counter()
    for subset in combinations(range(n), k):
        route = tuple(edits[i] for i in subset)
        for bits, ways in patterns:
            values = [scores[i][b] for i, b in zip(subset, bits, strict=True)]
            best = max(values)
            share = units // values.count(best)
            for i, b, v in zip(subset, bits, values, strict=True):
                if v == best:
                    random[i, b] += ways * share
                    if bits == route:
                        fixed[i, b] += share
    denominator = comb(n, k) * units
    result = []
    for counts, total in ((fixed, denominator), (random, denominator * perm(n, k))):
        require(sum(counts.values()) == total, "total mass")
        result.append({key: Fraction(v, total) for key, v in counts.items()})
    return result


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def verify(root):
    folder = root / "deployment"
    data = json.loads((folder / "plan.json").read_text())
    choices = json.loads((root / "allocation/choices.json").read_text())["choices"]
    outcomes = read(folder / "results/trials.csv")
    pairs = {(r["policy"], int(r["scene"])): int(r["outcome"] == "success") for r in outcomes}
    starts = data["scenes"]
    runs = {(int(r["rep"]), r["arm"]): r for r in read(root / "results/runs.csv")}
    policies = {r["policy"] for r in runs.values() if r["policy"]}
    require(len(starts) == 128 and len(policies) == 78, "panel")
    require(
        len(outcomes) == len(pairs) == 9984 and set(pairs) == set(product(policies, starts)),
        "coverage",
    )
    rates = {p: Fraction(100 * sum(pairs[p, s] for s in starts), len(starts)) for p in policies}
    rates[""] = Fraction(0)
    expected = json.loads((folder / "results/summary.json").read_text())["budgets"]
    frozen = {(r["rep"], r["arm"]): r for r in data["probabilities"]}
    require(len(runs) == 120 and set(runs) == set(frozen), "deployment choices")
    scores = {key: int(r["validation"]) if r["policy"] else -1 for key, r in runs.items()}
    for key, record in frozen.items():
        require(
            (record["policy"] or "") == runs[key]["policy"] and record["score"] == scores[key],
            "selection",
        )
    results = {}
    for arm in ("phase", "wrist"):
        routes = sorted(
            (r["rep"], int(any((x or 0) >= 2 for x in r["edit_arrivals"])))
            for r in choices
            if r["arm"] == arm
        )
        require([i for i, _ in routes] == list(range(1, 41)), "founders")
        edits = [flag for _, flag in routes]
        require(sum(edits) == 23, "edit count")
        arms = ("fresh", arm)
        per_group = [(scores[i, "fresh"], scores[i, arm]) for i, _ in routes]
        for k in (1, 4):
            (budget,) = [b for b in expected if b["searches"] == k]
            rule, mix = probabilities(per_group, edits, k)
            for label, mass in ((arm + "_rule", rule), (arm + "_random", mix)):
                mean = Fraction(0)
                for i, pos in product(range(40), range(2)):
                    key = (i + 1, arms[pos])
                    weight = mass.get((i, pos), 0)
                    target = frozen[key][f"chosen_{k}"].get(label, "0")
                    require(weight == Fraction(target), f"{label} selection probability")
                    mean += weight * rates[runs[key]["policy"]]
                require(abs(float(mean) - budget["methods"][label]["rate"]) < 1e-12, "mean")
                results[k, label] = float(mean)
    return results


if __name__ == "__main__":
    for (size, method), rate in verify(Path(__file__).resolve().parent).items():
        print(f"k={size}, {method} {rate:.6f}%")
