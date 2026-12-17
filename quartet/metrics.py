"""Prespecified quartet estimates. All score comparisons use integer numerators."""

from collections import Counter
from itertools import combinations
from math import log, prod, sqrt

import numpy as np
from scipy.stats import t as student

from study import design

from . import protocol
from .decisions import METHODS, UNITS, winners

PAIRS = {
    "primary": ("rule", "matched"),
    "secondary": ("rule", "fresh"),
    "other_primary": ("other_rule", "other_matched"),
    "other_secondary": ("other_rule", "fresh"),
}


def matrices(groups, key):
    return {
        name: np.asarray([g["methods"][name][key] for g in groups], dtype=np.int64)
        for name in METHODS
    }


def resamples(n, sites):
    rng = np.random.default_rng(protocol.BOOT_SEED)
    groups = rng.integers(n, size=(design.BOOTSTRAP, n))
    layouts = rng.integers(sites, size=(design.BOOTSTRAP, sites))
    return groups, layouts


def _interval(values):
    return np.quantile(values, [0.025, 0.975], method="linear").tolist()


def _span(values):
    return [min(values), max(values)] if len(values) else None


def estimate(delta, resample, missing):
    """Integer difference in 144ths, for each group by common assessment start."""
    n, sites = delta.shape
    totals = delta.sum(axis=1)
    scale = 100.0 / (UNITS * sites)
    values = totals * scale
    effect = float(values.mean())
    sd = float(values.std(ddof=1)) if n > 1 else None
    half = float(student.ppf(0.975, n - 1)) * sd / sqrt(n) if np.ptp(totals) else None
    radius = 200 * sqrt(log(40) / (2 * n))
    groups, layouts = resample
    # Draw each layout panel once per sample. All groups and methods see that panel.
    pooled = delta[groups].sum(axis=1)
    sampled = np.take_along_axis(pooled, layouts, axis=1)

    def excluding(k):
        if n <= k:
            return []
        return [
            float((totals.sum() - sum(totals[j] for j in removed)) * scale / (n - k))
            for removed in combinations(range(n), k)
        ]

    leave_one = excluding(1)
    leave_two = excluding(2)
    leave_layout = (
        ((totals.sum() - delta.sum(axis=0)) * 100 / (UNITS * n * (sites - 1))).tolist()
        if sites > 1
        else []
    )
    bound = [effect + float(f(missing, 0).sum()) * scale / n for f in (np.minimum, np.maximum)]
    return {
        "n": n,
        "effect_pp": effect,
        "group_pp": values.tolist(),
        "sample_sd_pp": sd,
        "student_half_width_pp": half,
        "student_95_pp": None if half is None else [effect - half, effect + half],
        "hoeffding_95_pp": [max(-100, effect - radius), min(100, effect + radius)],
        "bootstrap_95_pp": _interval(pooled.sum(axis=1) * scale / n),
        "crossed_95_pp": _interval(sampled.sum(axis=1) * scale / n),
        "positive": int(sum(totals > 0)),
        "zero": int(sum(totals == 0)),
        "negative": int(sum(totals < 0)),
        "leave_one_group_pp": leave_one,
        "one_group_range_pp": _span(leave_one),
        "leave_two_groups_pp": leave_two,
        "two_group_range_pp": _span(leave_two),
        "leave_one_layout_pp": leave_layout,
        "one_layout_range_pp": _span(leave_layout),
        "interruption_bounds_pp": bound,
    }


def _risk(totals, prob, denominator):
    mass = Counter()
    for count, p in zip(totals.flat, prob.flat, strict=True):
        if p:
            mass[int(count)] += int(p)
    if sum(mass.values()) != denominator:
        raise ValueError("Incomplete probability distribution")
    acc = 0
    for value in sorted(mass):
        acc += mass[value]
        if 2 * acc >= denominator:
            median = value
            break
    return {
        "win_count_units": {str(k): mass[k] for k in sorted(mass)},
        "denominator": denominator,
        "median_wins": median,
        "zero_percent": 100 * mass[0] / denominator,
        "at_least_one_percent": 100 * (denominator - mass[0]) / denominator,
        "at_least_five_percent": 100 * sum(v for k, v in mass.items() if k >= 5) / denominator,
    }


def method(groups, name, totals, deployed, entered, sites):
    n = len(groups)
    score = (deployed * totals).sum(axis=1)
    single = (entered * totals).sum(axis=1)
    ceiling = []
    for group, row in zip(groups, totals, strict=True):
        options = group["methods"][name]["assignments"]
        best = Counter()
        for bits in options:
            members, _ = winners(group["scores"], bits)
            best[int(max(row[i] for i in members))] += UNITS // len(options)
        ceiling.append(best)
    ceiling_totals = np.array([sum(v * c for v, c in m.items()) for m in ceiling])
    support = sum(ceiling, Counter())
    return {
        "rate_percent": float(score.mean() * 100 / (UNITS * sites)),
        "group_percent": (score * 100 / (UNITS * sites)).tolist(),
        "deployed": _risk(totals, deployed, UNITS * n),
        "single_percent": float(single.mean() * 100 / (4 * UNITS * sites)),
        "single_group_percent": (single * 100 / (4 * UNITS * sites)).tolist(),
        "single": _risk(totals, entered, 4 * UNITS * n),
        "hindsight_percent": float(ceiling_totals.mean() * 100 / (UNITS * sites)),
        "hindsight_group_percent": (ceiling_totals * 100 / (UNITS * sites)).tolist(),
        "any_candidate": _risk(
            np.array(list(support)), np.array(list(support.values())), UNITS * n
        ),
    }


def allocation_distribution(groups, totals, chosen):
    """Exact fixed-pool law. Average over ties before comparing assignment scores."""
    counts = Counter({0: 1})
    sizes = []
    for group, row in zip(groups, totals, strict=True):
        local = Counter()
        for bits in group["methods"]["matched"]["assignments"]:
            _, top = winners(group["scores"], bits)
            local[int(sum(row[i] for i in top) * (UNITS // len(top)))] += 1
        sizes.append(sum(local.values()))
        updated = Counter()
        for x, m in counts.items():
            for y, k in local.items():
                updated[x + y] += m * k
        counts = updated
    observed = int((totals * chosen).sum())
    size = prod(sizes)
    if sum(counts.values()) != size or not counts[observed]:
        raise ValueError("Missing assignment mass")
    beat = sum(v for k, v in counts.items() if k > observed)
    return {
        "per_group": sizes,
        "combinations": size,
        "observed_units": observed,
        "tie": counts[observed],
        "beat": beat,
        "tie_or_beat_fraction": (beat + counts[observed]) / size,
        "counts": {str(k): counts[k] for k in sorted(counts)},
    }


def summarize(groups, wins, lost):
    wins, lost = np.asarray(wins), np.asarray(lost)
    if (
        wins.shape != lost.shape
        or wins.ndim != 3
        or wins.shape[:2] != (len(groups), 8)
        or not len(groups)
        or not wins.shape[-1]
        or not np.isin([wins, lost], [0, 1]).all()
        or np.any(wins * lost)
    ):
        raise ValueError("Expected distinct binary win and interruption indicators")
    sites = wins.shape[-1]
    totals = wins.astype(np.int64).sum(axis=2)
    missed = lost.astype(np.int64).sum(axis=2)
    deployed = matrices(groups, "deployed")
    entered = matrices(groups, "entered")
    draws = resamples(len(groups), sites)
    methods = {k: method(groups, k, totals, deployed[k], entered[k], sites) for k in METHODS}
    contrasts = {}
    for label, (left, right) in PAIRS.items():
        weight = deployed[left] - deployed[right]
        delta = np.einsum("ij,ijk->ik", weight, wins.astype(np.int64))
        contrast = estimate(delta, draws, weight * missed)
        average = methods[left]["single_percent"] - methods[right]["single_percent"]
        contrasts[label] = {
            "left": left,
            "right": right,
            **contrast,
            "before_selection_pp": average,
            "selection_change_pp": contrast["effect_pp"] - average,
        }
    return {
        "quartets": len(groups),
        "layouts": sites,
        "methods": methods,
        "contrasts": contrasts,
        "interrupted": int(missed.sum()),
        "allocation_distribution": allocation_distribution(groups, totals, deployed["rule"]),
    }


def analyze(selection, test, scenes):
    groups = selection["groups"]
    jobs = [j for g in groups for j in g["jobs"]]
    if set(jobs) != set(test) or len(jobs) != len(test):
        raise ValueError("Incomplete assessment")
    programs = selection["receipt"]["programs"]
    panels = []
    for key in jobs:
        branch = test[key]
        rows = branch["trials"]
        if (
            [r["scene"] for r in rows] != scenes
            or any(branch[k] != v for k, v in programs[key].items())
            or any((r["outcome"] == "empty") != (branch["policy"] is None) for r in rows)
        ):
            raise ValueError("Assessment programs or layouts changed")
        panels.append([r["outcome"] for r in rows])
    outcomes = np.array(panels).reshape(len(groups), 8, len(scenes))
    return summarize(groups, outcomes == "success", outcomes == "interrupted")
