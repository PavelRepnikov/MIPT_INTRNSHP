"""Matched edit analysis. Each independent search contributes at most one parent."""

from collections import Counter
from statistics import mean

import numpy as np

from . import analysis

PHASES = ("grasp", "place")


def per_parent(selection, rows, scenes):
    first = selection["first"]
    anchor = set(rows[0]["solved"])
    complete = rows[0]["status"] != "interrupted"
    checks = first["checks"]
    result = {
        "job": selection["job"],
        "policy": first["policy"],
        "flagged": first["flagged"],
        "checks": checks,
        "votes": first["votes"],
        "inconclusive_only": not any(checks.get(c) for c in ("redirect", "not_blocked")),
        "parent_rate": len(anchor) / len(scenes) if complete else None,
    }
    for phase in PHASES:
        children = [r for r in rows if r["phase"] == phase]
        solved = [set(c["solved"]) for c in children]
        assigned = len(children) * len(scenes)
        wins = sum(map(len, solved))
        result[phase] = {
            "assigned": assigned,
            "successes": wins,
            "rate": wins / assigned,
            "change": wins / assigned - result["parent_rate"] if complete else None,
            "recovered": sum(len(after - anchor) for after in solved) if complete else None,
            "lost": sum(len(anchor - after) for after in solved) if complete else None,
            "status": dict(Counter(c["status"] for c in children)),
        }
    result["difference"] = result["grasp"]["rate"] - result["place"]["rate"]
    return result


def _group(rows):
    if not rows:
        return None
    return {
        "n": len(rows),
        "unique_sources": len({r["policy"] for r in rows}),
        "parent": mean(r["parent_rate"] for r in rows),
        **{p: mean(r[p]["rate"] for r in rows) for p in PHASES},
        "difference": analysis.estimate([r["difference"] for r in rows]),
    }


def summarize(rows):
    """Resample parents separately within each group. Preserve empty groups explicitly."""
    flagged = [r for r in rows if r["flagged"]]
    others = [r for r in rows if not r["flagged"]]
    result = {
        "flagged": _group(flagged),
        "unflagged": _group(others),
        "inconclusive_only": _group([r for r in others if r["inconclusive_only"]]),
        "interaction": None,
        "ci95": None,
    }
    if flagged and others:
        values = [result[group]["difference"] for group in ("flagged", "unflagged")]
        result["interaction"] = values[0]["mean"] - values[1]["mean"]
        if min(len(flagged), len(others)) > 1:
            rng = np.random.default_rng(20261213)
            left, right = [
                rng.choice(item["values"], size=(10000, item["n"])).mean(axis=1) for item in values
            ]
            result["ci95"] = np.percentile(left - right, [2.5, 97.5]).tolist()
    return result
