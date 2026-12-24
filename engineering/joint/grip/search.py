"""Discover a small library, then learn where the original pickup needs changing."""

import random
from dataclasses import asdict

import numpy as np

from .. import evolution
from ..policy import require
from .controller import BOUNDS, ORIGINAL, Grasp

PAIRS = 40
DRAWS = 18
SLOTS = 40
MINIMUM = 4
MODES = ("parent", "fixed", "single", "double")


def pairs(scenes, features, scores):
    """Match native failures to distinct successes on public volume and reach."""
    cases = list(zip(scenes, features, scores, strict=True))
    wins = [(s, f) for s, f, y in cases if y == "W"]
    result = []
    for s, x, outcome in cases:
        if outcome != "-" or not wins:
            continue

        def distance(pair, a=x):
            b = pair[1]
            return (a[0] - b[0]) ** 2 + 4 * (a[1] - b[1]) ** 2

        found = min(wins, key=distance)
        wins.remove(found)
        result.extend((s, found[0]))
        if len(result) == PAIRS * 2:
            break
    require(result, "at least one matched pair")
    return result


def upper(features):
    count = (len(features) + 3) // 4
    return [
        sorted(range(len(features)), key=lambda i, k=k: -features[i][k])[:count] for k in (0, 1)
    ]


def rank(row, focus):
    if not focus:
        return evolution.rank(row)
    sample = [row["outcomes"][i] for i in focus]
    return (-sample.count("W"), sample.count("E"), *evolution.rank(row))


def propose(history, groups, seed):
    slot = len(history)
    require(0 < slot < SLOTS, "grasp search budget")
    rng = random.Random(f"{seed}/{slot}")
    prior = [r["grasp"] for r in history]
    prior[0] = asdict(ORIGINAL)
    focus = [None, *groups][slot % 3]
    ranking = sorted(history, key=lambda r: rank(r, focus))
    for _ in range(512):
        if slot <= DRAWS:
            parent = None
            values = asdict(ORIGINAL)
            fields = list(BOUNDS)
            if slot % 3 == 1:
                fields = ["rear_mm"]
            elif slot % 3 == 2:
                fields = fields[1:]
            for k in fields:
                values[k] = rng.randint(*BOUNDS[k])
        else:
            ancestor = rng.choices(ranking[:4], weights=(4, 3, 2, 1))[0]
            parent = ancestor["slot"]
            values = prior[parent].copy()
            for k in rng.sample(list(BOUNDS), rng.choice([1, 2])):
                lo, hi = BOUNDS[k]
                if rng.randrange(2):
                    radius = max(1, (hi - lo) // 6)
                    lo, hi = max(lo, values[k] - radius), min(hi, values[k] + radius)
                n = rng.randint(lo, hi - 1)
                values[k] = n + int(n >= values[k])
        if values not in prior:
            return {
                "slot": slot,
                "parent": parent,
                "focus": None if parent is None else ["all", "volume", "reach"][slot % 3],
                "grasp": asdict(Grasp(**values)),
            }
    raise ValueError("No unused pickup strategy")


def library(history, groups):
    """Retain generalists, specialists, and pickups that cover different misses."""
    require(len(history) == SLOTS, "complete screen")
    other = history[1:].copy()
    keep = [history[0]]
    for focus in [None, None, *groups]:
        best = min(other, key=lambda r, f=focus: rank(r, f))
        other.remove(best)
        keep.append(best)
    for _ in range(2):
        missing = [
            i for i in range(len(keep[0]["outcomes"])) if all(r["outcomes"][i] != "W" for r in keep)
        ]
        best = min(other, key=lambda r, f=missing: rank(r, f))
        other.remove(best)
        keep.append(best)
    return [r["slot"] for r in keep]


def constant(slot):
    return {"default": slot, "tests": []}


def choose(rule, x):
    for k, cut, slot in rule["tests"]:
        if x[k] > cut:
            return slot
    return rule["default"]


def fit(features, rows):
    """Exact one- and two-test routing over a quantized grid. Tie-breaks are public."""
    x = np.asarray(features, dtype=int)
    require(x.shape == (len(features), 2) and len(features) >= 3 * MINIMUM, "fitting sample")
    rows = sorted(rows, key=lambda r: r["slot"])
    slots = [r["slot"] for r in rows]
    require(slots[0] == 0 and len(set(slots)) == len(slots) >= 2, "pickup library")
    y = np.array([list(r["outcomes"]) for r in rows])
    require(y.shape == (len(rows), len(x)) and np.isin(y, ["-", "W", "E"]).all(), "scores")
    wins, errors = (y == "W").astype(int), (y == "E").astype(int)
    # A threshold on an exact grid point leaves equality with the parent.
    cuts = {}
    for k, unit in enumerate((10, 5)):
        cuts[k] = [
            (k, t, x[:, k] > t)
            for t in range(int(x[:, k].min()) // unit * unit, int(x[:, k].max()), unit)
        ]
    best = {}

    def visit(branches):
        free = np.ones(len(x), bool)
        tests, w, e = [], 0, 0
        for k, threshold, high in branches:
            mask = free & high
            if mask.sum() < MINIMUM:
                return
            free &= ~high
            counts, faults = wins @ mask, errors @ mask
            arm = min(range(1, len(slots)), key=lambda i: (-counts[i], faults[i], slots[i]))
            tests.append([k, threshold, slots[arm]])
            w += int(counts[arm])
            e += int(faults[arm])
        if free.sum() < MINIMUM:
            return
        w += int(wins[0] @ free)
        e += int(errors[0] @ free)
        key = (-w, e, int((~free).sum()), tests)
        size = len(branches)
        if size not in best or key < best[size]:
            best[size] = key

    for a, b in ((0, 1), (1, 0)):
        for first in cuts[a]:
            visit((first,))
            for second in cuts[b]:
                visit((first, second))
    require(set(best) == {1, 2}, "supported branches")
    return {
        "parent": constant(0),
        "fixed": constant(min(rows, key=evolution.rank)["slot"]),
        "single": {"default": 0, "tests": best[1][3]},
        "double": {"default": 0, "tests": best[2][3]},
    }


def preferred(scores):
    """Always give simpler programs priority when validation results tie."""
    return min(MODES, key=lambda k: (-scores[k]["wins"], scores[k]["errors"], MODES.index(k)))
