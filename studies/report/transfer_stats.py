"""Descriptive matched transfer of frozen program choices across searches and layouts."""

from collections import Counter

import numpy as np

from .transfer import ROLES

SEED = 20261214
DRAWS = 10_000


def _sensitivity(delta, *, draws=DRAWS):
    """Resample the same search rows and layout columns for both compared programs."""
    searches, scenes = delta.shape
    if min(searches, scenes) < 2:
        raise ValueError("Both dimensions need replication")
    rng = np.random.default_rng(SEED)
    by_search = delta.sum(axis=1)
    fixed, crossed = np.empty(draws), np.empty(draws)
    for i in range(draws):
        rows = rng.integers(searches, size=searches)
        columns = rng.integers(scenes, size=scenes)
        fixed[i] = by_search[rows].sum()
        crossed[i] = delta[rows[:, None], columns].sum()

    def interval(samples):
        return (100 * np.percentile(samples, [2.5, 97.5]) / delta.size).tolist()

    def omit(axis):
        contribution = delta.sum(axis=axis)
        remainder = delta.size - delta.shape[axis]
        values = 100 * (delta.sum() - contribution) / remainder
        return [float(values.min()), float(values.max())]

    return {
        "search_interval_pp": interval(fixed),
        "crossed_interval_pp": interval(crossed),
        "omit_search_pp": omit(1),
        "omit_layout_pp": omit(0),
    }


def _compare(groups, scenes, episodes, baseline, *, draws=DRAWS):
    """Identify exact matched changes and bounds under missing executions."""
    movements = []
    differences = []
    counts = Counter(complete=0, recovered=0, lost=0, retained=0, neither=0)
    lower = upper = 0
    for group in groups:
        a, b = group[baseline], group["final"]
        row = {"seed": group["seed"], "before": a, "after": b}
        changes = {name: [] for name in ("recovered", "lost", "retained", "incomplete")}
        delta = []
        for scene in scenes:
            u, v = (episodes[key, scene]["success"] for key in (a, b))
            if u is None or v is None:
                changes["incomplete"].append(scene)
                if a != b:
                    lower += (0 if v is None else v) - (1 if u is None else u)
                    upper += (1 if v is None else v) - (0 if u is None else u)
                continue
            delta.append(v - u)
            counts["complete"] += 1
            if u and v:
                changes["retained"].append(scene)
            elif v:
                changes["recovered"].append(scene)
            elif u:
                changes["lost"].append(scene)
            else:
                counts["neither"] += 1
        counts.update({k: len(v) for k, v in changes.items()})
        movements.append({**row, **changes})
        differences.append(delta)

    n = len(groups) * len(scenes)
    net = counts["recovered"] - counts["lost"]
    result = {
        "assigned": n,
        **counts,
        "changed_program": sum(g[baseline] != g["final"] for g in groups),
        "observed_net_wins": net,
        "difference_bounds_pp": [(net + lower) * 100 / n, (net + upper) * 100 / n],
        "by_search": movements,
    }
    if counts["incomplete"]:
        return result
    values = np.asarray(differences, dtype=np.int64)
    by_search = values.sum(axis=1)
    return {
        **result,
        "difference_pp": 100 * net / n,
        "searches_better": int((by_search > 0).sum()),
        "searches_worse": int((by_search < 0).sum()),
        "searches_tied": int((by_search == 0).sum()),
        **_sensitivity(values, draws=draws),
    }


def _describe(trials):
    wins = [e for e in trials if e["success"] == 1]
    measured = [e for e in trials if e["success"] is not None]
    return {
        "assigned": len(trials),
        "executed": len(measured),
        "lifted": sum(e["lifted"] for e in measured),
        "entered": sum(e["entered"] for e in measured),
        "successes": len(wins),
        "win_layouts": sorted({t["scene"] for t in wins}),
        "win_searches": sorted({t["seed"] for t in wins}),
        "outcomes": dict(Counter(t["outcome"] for t in trials)),
    }


def summarize(design, trials, *, draws=DRAWS):
    """Reuse identical programs once per role, and only once in the execution ledger."""
    groups = design["roles"]
    scenes = design["development_scenes"]
    lookup = {(e["program"], e["scene"]): e for e in trials}
    expected = {(g[r], s) for g in groups for r in ROLES for s in scenes}
    if len(lookup) != len(trials) or lookup.keys() != expected:
        raise ValueError("Expected one assignment per program and layout")
    result = {"executions": _describe(trials), "roles": {}, "comparisons": {}}
    details = []
    for role in ROLES:
        rows = []
        for group in groups:
            key = group[role]
            subset = [lookup[key, s] for s in scenes]
            if any(e["seed"] != group["seed"] for e in subset):
                raise ValueError("Program belongs to another search")
            d = _describe(subset)
            details.append(
                {
                    "seed": group["seed"],
                    "role": role,
                    "program": key,
                    "policy": design["policies"][key],
                    **{k: d[k] for k in ("assigned", "executed", "lifted", "entered", "successes")},
                    "solved": " ".join(map(str, d["win_layouts"])),
                }
            )
            rows.extend(subset)
        result["roles"][role] = _describe(rows)
        if role != "final":
            result["comparisons"]["final_minus_" + role] = _compare(
                groups, scenes, lookup, role, draws=draws
            )
    return result, details


def examples(summary):
    """Use only the first matched gain and loss per successful evolution lineage."""
    comparison = summary["comparisons"]["final_minus_founder"]
    for row in comparison["by_search"]:
        if row["seed"] not in (1112, 1116, 1122):
            continue
        for direction in ("recovered", "lost"):
            if row[direction]:
                yield direction, row["before"], row["after"], min(row[direction])
