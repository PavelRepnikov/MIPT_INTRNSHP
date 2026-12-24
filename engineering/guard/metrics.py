"""Prespecified paired comparisons on the independent test panel."""

from collections import Counter, defaultdict
from statistics import mean

from . import planning
from .scoring import FAULTS, GAP, WIN, require

DRAWS = 10000
PRIMARY = ("focused", "open")
CONTRASTS = (
    PRIMARY,
    ("post", "open"),
    ("wrapped", "post"),
    ("focused", "wrapped"),
    ("open", "parent"),
    ("post", "parent"),
    ("wrapped", "parent"),
    ("focused", "parent"),
)


def exact(totals):
    """Sign randomization. Zero differences cancel out of numerator and denominator."""
    weights = Counter({0: 1})
    for n in totals:
        if n:
            more = Counter()
            for current, k in weights.items():
                more[current + n] += k
                more[current - n] += k
            weights = more
    observed = abs(sum(totals))
    extreme = sum(n for x, n in weights.items() if abs(x) >= observed)
    return {
        "tail": extreme,
        "assignments": sum(weights.values()),
        "p": extreme / sum(weights.values()),
    }


def interval(values, families, draws=DRAWS):
    """Paired pairs of draws across whole families and shared layouts.

    Repeatedly drawing a large family adds all its members repeatedly to the
    numerator and denominator. Every parent in the resulting draw has equal weight.
    """
    import numpy as np

    matrix = np.asarray(values, dtype=np.int32)
    group = sorted(set(families))
    membership = np.asarray([[f == g for f in families] for g in group], dtype=np.int32)
    grouped = membership @ matrix
    size = membership.sum(axis=1)
    n, m = matrix.shape
    require(n == len(families) > 0 and m > 0 and draws > 0, "crossed sample")
    rng = np.random.default_rng(planning.SEEDS["bootstrap"])
    family = rng.integers(len(group), size=(draws, len(group)))
    samples = np.empty(draws)
    for start in range(0, draws, 100):
        subset = family[start : start + 100]
        positions = rng.integers(m, size=(len(subset), m))
        sampled = grouped[subset].sum(axis=1)
        numerators = np.take_along_axis(sampled, positions, axis=1).sum(axis=1)
        denominators = size[subset].sum(axis=1) * m
        samples[start : start + len(subset)] = 100 * numerators / denominators
    return np.percentile(samples, [2.5, 97.5]).tolist() if np.ptp(samples) else None


def sensitivity(slots, families, totals, m):
    delta = sum(totals)
    n = len(slots)
    groups = defaultdict(list)
    for key, v in zip(families, totals, strict=True):
        groups[key].append(v)
    by_family = {
        k: {
            "parents": len(v),
            "difference": sum(v),
            "effect_pp": 100 * sum(v) / (len(v) * m),
            "contribution_pp": 100 * sum(v) / (n * m),
            "omitting_pp": 100 * (delta - sum(v)) / ((n - len(v)) * m) if n > len(v) else None,
        }
        for k, v in sorted(groups.items())
    }
    return {
        "families": by_family,
        "equal_family_pp": mean(r["effect_pp"] for r in by_family.values()),
        "largest_absolute_contribution": max(
            by_family, key=lambda k: abs(by_family[k]["difference"])
        ),
        "parents": [
            {
                "slot": s,
                "family": f,
                "difference": d,
                "omitting_pp": 100 * (delta - d) / ((n - 1) * m) if n > 1 else None,
            }
            for s, f, d in zip(slots, families, totals, strict=True)
        ],
    }


def contrast(blocks, first, second, *, fault=False, intervals=True):
    """Each block carries the parent slot, family, source identifiers and observed outcomes."""
    m = len(blocks[0]["outcomes"][first])
    require(m > 0, "positive assessment")
    coded = []
    loose_first = loose_second = 0
    families = []
    slots = []
    events = FAULTS if fault else {WIN}
    for b in blocks:
        x, y = b["outcomes"][first], b["outcomes"][second]
        require(len(x) == len(y) == m, "common assessment")
        if b["entries"][first] == b["entries"][second]:
            require(x == y, "shared execution")
        else:
            loose_first += x.count(GAP)
            loose_second += y.count(GAP)
        coded.append([int(a in events) - int(c in events) for a, c in zip(x, y, strict=True)])
        families.append(b["family"])
        slots.append(b["slot"])
    totals = list(map(sum, coded))
    n = m * len(blocks)
    value = sum(totals)
    result = {
        "first": first,
        "second": second,
        "positions": n,
        "difference": value,
        "effect_pp": 100 * value / n,
        "lower_pp": 100 * (value - loose_second) / n,
        "upper_pp": 100 * (value + loose_first) / n,
        "positive": sum(v > 0 for v in totals),
        "ties": totals.count(0),
        "negative": sum(v < 0 for v in totals),
        "sensitivity": sensitivity(slots, families, totals, m),
    }
    if intervals:
        result["crossed_95_pp"] = interval(coded, families)
    if (first, second) == PRIMARY and not fault:
        result.update(randomization=exact(totals), observed_half_point=200 * value >= n)
    return result


def estimate(blocks, *, intervals=True):
    require(
        blocks and len({b["slot"] for b in blocks}) == len(blocks), "independent parent addresses"
    )
    return {
        "parents": len(blocks),
        "families": len({b["family"] for b in blocks}),
        "layouts": len(blocks[0]["outcomes"]["parent"]),
        "primary": "focused-open",
        "draws": DRAWS if intervals else None,
        "success": {f"{a}-{b}": contrast(blocks, a, b, intervals=intervals) for a, b in CONTRASTS},
        "faults": {
            f"{a}-{b}": contrast(blocks, a, b, fault=True, intervals=intervals)
            for a, b in CONTRASTS
        },
    }


def examples(ordered):
    """Return one-based (slot, trial) addresses in the frozen assignment order."""
    out = dict.fromkeys(("recovery", "lost", "protected", "blocked"))
    for b in ordered:
        x = b["outcomes"]
        for i, (old, plain, new) in enumerate(
            zip(x["parent"], x["open"], x["focused"], strict=True), 1
        ):
            if GAP in (old, plain, new):
                continue
            key = [b["slot"], i]
            if old in FAULTS and new == WIN and not out["recovery"]:
                out["recovery"] = key
            if old == WIN and new != WIN and not out["lost"]:
                out["lost"] = key
            if old == WIN and plain != WIN and new == WIN and not out["protected"]:
                out["protected"] = key
            if old != WIN and plain == WIN and new != WIN and not out["blocked"]:
                out["blocked"] = key
    return out
