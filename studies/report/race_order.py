"""Sensitivity of the frozen validation race to the order of its screening layouts."""

import argparse
import json
from functools import cache
from itertools import combinations
from math import comb
from pathlib import Path

import numpy as np

from search import logs
from study import design

from . import check_race, diagnostics, race_plan
from .check_main import require, rows

HALF, FIRST = 20, 4
DRAWS, SEED = 10000, 2026121601
SUBSETS = np.asarray(list(combinations(range(HALF), FIRST)))


@cache
def ways(margin, positive, negative, count):
    """Count subsets where the higher-priority finalist wins outright or ties."""
    tied = HALF - FIRST - positive - negative
    return sum(
        comb(positive, p) * comb(negative, n) * comb(tied, count - p - n)
        for p in range(min(count, positive) + 1)
        for n in range(min(count - p, negative) + 1)
        if margin + p - n >= 0
    )


def finalists(screen, initial):
    """Rows are in frozen tie order. Restore that order after the first cut."""
    scores = screen[:, initial].sum(axis=2).T
    return np.sort(np.argsort(-scores, axis=1, kind="stable")[:, :2], axis=1).T


def exact(screen):
    """Return integer weights over slots, with all possible first and second sets equally likely."""
    require(
        2 <= len(screen) <= 10 and screen.shape[1:] == (HALF,) and np.isin(screen, [0, 1]).all(),
        "binary screening matrix",
    )
    k = len(screen)
    extra = HALF - 2 * k
    denominator = comb(HALF, FIRST) * comb(HALF - FIRST, extra)
    a, b = finalists(screen, SUBSETS)
    net = screen[a].astype(int) - screen[b].astype(int)
    initial = np.take_along_axis(net, SUBSETS, axis=1)
    margin = initial.sum(axis=1)
    pos = (net > 0).sum(axis=1) - (initial > 0).sum(axis=1)
    neg = (net < 0).sum(axis=1) - (initial < 0).sum(axis=1)
    count = np.asarray(
        [ways(int(m), int(p), int(n), extra) for m, p, n in zip(margin, pos, neg, strict=True)]
    )
    weight = np.zeros(k, dtype=np.int64)
    np.add.at(weight, a, count)
    np.add.at(weight, b, comb(HALF - FIRST, extra) - count)
    require(weight.sum() == denominator and np.all(weight >= 0), "selection weight")
    return weight.tolist(), denominator


def winners(screen, orders):
    """Evaluate the same fixed rule on a matrix of complete permutations."""
    a, b = finalists(screen, orders[:, :FIRST])
    stop = FIRST + HALF - 2 * len(screen)
    x, y = [np.take_along_axis(screen[idx], orders[:, :stop], axis=1).sum(axis=1) for idx in (a, b)]
    return np.where(x >= y, a, b)


def one(group, side, screen, assess, orders, recorded):
    slots = [p["slot"] for p in group["priority"]]
    two, race = [recorded[group["job"], side, name] for name in ("two", "race")]
    base = slots.index(int(two["slot"]))
    chosen = winners(screen, np.arange(HALF)[None, :])[0]
    weights, denom = exact(screen)
    require(slots[chosen] == int(race["slot"]) and weights[chosen] > 0, "saved race selection")
    require(
        int(assess[base]) == int(two["assessment"])
        and int(assess[chosen]) == int(race["assessment"]),
        "saved assessment",
    )
    selected = winners(screen, orders)
    require(all(weights[s] > 0 for s in np.unique(selected)), "simulated slot probability")
    return {
        **{k: group[k] for k in ("job", "task", "method", "repetition")},
        "screen": side,
        "same_leader": len(set(group["checkpoints"])) == 1,
        "two_slot": slots[base],
        "original_slot": slots[chosen],
        "two": int(assess[base]),
        "original": int(assess[chosen]),
        "available": sum(x > 0 for x in weights),
        "expected": sum(w * int(v) for w, v in zip(weights, assess, strict=True)) / denom,
        "original_probability": weights[chosen] / denom,
        "denominator": denom,
        "numerators": json.dumps(dict(zip(slots, weights, strict=True)), separators=(",", ":")),
        "probabilities": json.dumps(
            {s: w / denom for s, w in zip(slots, weights, strict=True)}, separators=(",", ":")
        ),
    }, assess[selected]


def summarize(pairs):
    cases, simulated = zip(*pairs, strict=True)
    total = HALF * len(cases)
    two = sum(r["two"] for r in cases)
    original = sum(r["original"] for r in cases)
    expected = sum(r["expected"] for r in cases)
    delta = 100 * (np.sum(simulated, axis=0) - two) / total
    return {
        "decisions": len(cases),
        "assessments": total,
        "variable": sum(r["available"] > 1 for r in cases),
        "two": two,
        "original": original,
        "expected": expected,
        "original_pp": 100 * (original - two) / total,
        "expected_pp": 100 * (expected - two) / total,
        "mean_pp": float(delta.mean()),
        "percentiles_pp": np.percentile(delta, [2.5, 50, 97.5]).tolist(),
        "positive": int(np.count_nonzero(delta > 0)),
        "zero": int(np.count_nonzero(delta == 0)),
        "negative": int(np.count_nonzero(delta < 0)),
    }


def evaluate(directory, registered):
    check_race.verify(directory, registered)
    plan = logs.read(race_plan.PLAN)
    values = {
        (x["task"], x["policy"], int(x["scene"])): x["outcome"] == "success"
        for x in rows(directory / "trials.csv")
    }
    recorded = {(x["job"], x["screen"], x["rule"]): x for x in rows(directory / "choices.csv")}
    rng = np.random.default_rng(SEED)
    orders = {
        (task, side): np.stack([rng.permutation(HALF) for _ in range(DRAWS)])
        for task in design.PRIMARY
        for side in ("X", "Y")
    }
    pairs = []
    for group in plan["groups"]:
        task = group["task"]
        panel = np.array(
            [
                [values[task, p["policy"], scene] for scene in plan["panels"][task]]
                for p in group["priority"]
            ],
            dtype=int,
        )
        x, y = np.split(panel, 2, axis=1)
        for side, screen, assess in (("X", x, y), ("Y", y, x)):
            pairs.append(one(group, side, screen, assess.sum(axis=1), orders[task, side], recorded))
    require(
        len(pairs) == 240 and sum(p[0]["same_leader"] for p in pairs) == 128, "complete order study"
    )
    summary = {"seed": SEED, "draws": DRAWS, "overall": summarize(pairs)}
    for key, same in (("same", True), ("different", False)):
        summary[key] = summarize([p for p in pairs if p[0]["same_leader"] == same])
    for task in design.PRIMARY:
        for method in ("phase", "fresh"):
            summary[f"{task}/{method}"] = summarize(
                [p for p in pairs if p[0]["task"] == task and p[0]["method"] == method]
            )
    return [p[0] for p in pairs], summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--results", type=Path, default=race_plan.PLAN.parent / "results")
    parser.add_argument(
        "--registered", type=Path, default=race_plan.PLAN.parent.parent / "results" / "registered"
    )
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    choices, summary = evaluate(args.results, args.registered)
    table, index = args.output / "decisions.csv", args.output / "summary.json"
    if args.verify:
        require(json.loads(index.read_text()) == summary, "order sensitivity totals")
        require(
            rows(table) == [{k: str(v) for k, v in c.items()} for c in choices],
            "order sensitivity decisions",
        )
    else:
        args.output.mkdir(parents=True)
        diagnostics._csv(table, choices)
        diagnostics._json(index, summary)
    print(summary["overall"])


if __name__ == "__main__":
    main()
