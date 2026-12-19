"""Small exact search over camera thresholds and terminal robot programs."""

from dataclasses import dataclass

import numpy as np

from ..policy import require
from .geometry import FEATURES, route


@dataclass(frozen=True)
class Fit:
    tree: int | list
    wins: int
    errors: int
    win_steps: int
    splits: int


def key(fit, n):
    """Charge one win per 128 training layouts per split. Prefer fewer splits on ties."""
    return n * fit.splits - 128 * fit.wins, fit.splits, fit.errors, fit.win_steps


def fit(x, y, depth):
    """Optimize across both levels. The children need not improve in isolation."""
    n = len(x)
    require(depth in (0, 1, 2) and len(y) == n and n > 0, "training set")
    minimum = (n + 7) // 8

    def visit(indices, remaining):
        totals = y[indices].sum(axis=0).tolist()
        i = min(range(len(totals)), key=lambda i: (-totals[i][0], *totals[i][1:], i))
        best = Fit(i, *totals[i], 0)
        if remaining and len(indices) >= 2 * minimum:
            for j in range(len(FEATURES)):
                values = x[indices, j]
                ordered = np.sort(values)
                cuts = sorted({int(ordered[len(indices) * q // 8 - 1]) for q in range(1, 8)})
                for cut in cuts:
                    mask = values <= cut
                    if min(mask.sum(), len(indices) - mask.sum()) < minimum:
                        continue
                    a = visit(indices[mask], remaining - 1)
                    b = visit(indices[~mask], remaining - 1)
                    trial = Fit(
                        [j, cut, a.tree, b.tree],
                        a.wins + b.wins,
                        a.errors + b.errors,
                        a.win_steps + b.win_steps,
                        1 + a.splits + b.splits,
                    )
                    if key(trial, n) < key(best, n):
                        best = trial
        return best

    return visit(np.arange(n), depth)


def choices(tree, x):
    return [route(tree, r) for r in x]


def tally(y, labels):
    wins, errors, steps = y[np.arange(len(y)), labels].sum(axis=0).tolist()
    return {"starts": len(labels), "wins": wins, "errors": errors, "win_steps": steps}


def learn(features, outcomes):
    """Only public geometry and (win, error, commands on wins) reach model selection."""
    x, y = np.asarray(features), np.asarray(outcomes)
    require(
        x.ndim == 2
        and x.shape[1] == len(FEATURES)
        and y.ndim == 3
        and y.shape[2] == 3
        and len(x) == len(y) >= 32
        and len(x) % 4 == 0,
        "training shapes",
    )
    folds = np.arange(len(x)) % 4
    candidates = []
    for depth in (0, 1, 2):
        held = np.full(len(x), -1)
        trees = []
        for i in range(4):
            test = folds == i
            fitted = fit(x[~test], y[~test], depth)
            held[test] = choices(fitted.tree, x[test])
            trees.append(fitted.tree)
        require(min(held) >= 0, "held-out coverage")
        whole = fit(x, y, depth)
        labels = choices(whole.tree, x)
        training = tally(y, labels)
        require(
            (training["wins"], training["errors"], training["win_steps"])
            == (whole.wins, whole.errors, whole.win_steps),
            "tree traversal",
        )
        candidates.append(
            {
                "depth": depth,
                "folds": trees,
                "held": tally(y, held),
                "fit": training,
                "tree": whole.tree,
                "splits": whole.splits,
            }
        )

    def validate(row):
        item = row["held"]
        return -item["wins"], item["errors"], item["win_steps"], row["depth"]

    choice = min(candidates[1:], key=validate)
    return {
        "candidates": candidates,
        "fixed": candidates[0]["tree"],
        "depth": choice["depth"],
        "tree": choice["tree"],
        "any_training_win": int(y[:, :, 0].max(axis=1).sum()),
    }
