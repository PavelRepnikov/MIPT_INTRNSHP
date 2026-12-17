"""Portable recomputation of the quartet experiment from CSV and four receipts.

Uses NumPy and SciPy. It never imports the study, evaluator, or model client.
Run directly as a script in the review copy or as a module in the checkout.
"""

import argparse
import math
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy import stats

if __package__:
    from . import recount
else:
    import recount

require = recount.require
METHODS = ("rule", "matched", "fresh", "wrist", "other_rule", "other_matched")
UNITS = 144


def equal(left, right, label):
    require(
        np.shape(left) == np.shape(right) and np.allclose(left, right, atol=1e-9, rtol=0), label
    )


def candidates(bits):
    return [2 * i + int(v) for i, v in enumerate(bits)]


def options(bits):
    return sorted(
        [[int(i in chosen) for i in range(4)] for chosen in combinations(range(4), sum(bits))]
    )


def law(scores, bits, search=None):
    indices = candidates(bits)

    def key(i):
        return scores[i], search[i] if search is not None else 0

    top = max(map(key, indices))
    return [j for j in indices if key(j) == top]


def units(mass):
    result = [p * UNITS for p in mass]
    require(all(int(p) == p for p in result), "probability denominator")
    return [int(p) for p in result]


def subset(rows, **filters):
    return [r for r in rows if all(r[k] == str(v) for k, v in filters.items())]


def group_laws(number, flat, runs, record, extra):
    """Enumerate choices by combinations, assigning exact rational probabilities."""
    pairs = flat["choices"][4 * (number - 1) : 4 * number]
    rule, other = ([int(p[k] == "wrist") for p in pairs] for k in ("choice", "other_view"))
    choices = {
        "rule": [rule],
        "matched": options(rule),
        "wrist": [[1] * 4],
        "fresh": [[0] * 4],
        "other_rule": [other],
        "other_matched": options(other),
    }
    keys = [r["job"] for r in runs]
    wins = [int(r["wins"]) for r in runs]
    scores = [int(r["score"]) for r in runs]
    search = [int(r["selected_search_wins"]) for r in runs]
    tie = law(scores, rule, search)
    updated = [UNITS // len(tie) if i in tie else 0 for i in range(8)]
    if record:
        require(
            record["group"] == extra["group"] == number
            and record["jobs"] == extra["jobs"] == keys
            and record["scores"] == extra["validation"] == scores
            and extra["search"] == search
            and extra["tiebreak"] == updated,
            "frozen ranking",
        )
    cells = {}
    for method, arms in choices.items():
        entered = [Fraction()] * 8
        selected = [Fraction()] * 8
        local = []
        available = []
        entries = subset(flat["assignments"], group=number, method=method)
        for k, (bits, r) in enumerate(zip(arms, entries, strict=True), 1):
            top = law(scores, bits)
            indexes = candidates(bits)
            for i in indexes:
                entered[i] += Fraction(1, len(arms))
            for i in top:
                selected[i] += Fraction(1, len(arms) * len(top))
            tied = sum(wins[i] for i in top)
            best = max(wins[i] for i in indexes)
            local.append(tied * (UNITS // len(top)))
            available.append(best)
            require(
                int(r["order"]) == k
                and r["assignment"] == "".join("EW"[i] for i in bits)
                and int(r["options"]) == len(arms)
                and int(r["top_validation"]) == scores[top[0]]
                and int(r["ties"]) == len(top)
                and int(r["sum_tied_wins"]) == tied
                and int(r["best_available_wins"]) == best
                and int(r["weight_per_winner"]) * len(arms) * len(top) == UNITS
                and r["winning_positions"] == " ".join(str(i + 1) for i in top),
                "assignment row",
            )
        a, b = units(entered), units(selected)
        require(sum(a) == 4 * UNITS and sum(b) == UNITS, "probability mass")
        if record:
            require(
                record["methods"][method] == {"entered": a, "deployed": b, "assignments": arms},
                "deployment receipt",
            )
            if method == "rule":
                require(b == extra["uniform"], "tie baseline")
        for j, (w, r) in enumerate(
            zip(subset(flat["weights"], group=number, method=method), runs, strict=True)
        ):
            require(
                all(
                    w[k] == r[k]
                    for k in ("job", "policy", "rep", "arm", "score", "wins", "interrupted")
                )
                and int(w["position"]) == j + 1
                and int(w["entered"]) == a[j]
                and int(w["deployed"]) == b[j]
                and w["tiebreak"] == (str(updated[j]) if method == "rule" else ""),
                "weight row",
            )
        cells[method] = {"entry": a, "selection": b, "pool": local, "available": available}
    g = flat["groups"][number - 1]
    require(
        int(g["group"]) == number
        and int(g["edits"]) == sum(rule)
        and g["assignment"] == "".join("EW"[i] for i in rule)
        and int(g["matched_options"]) == len(choices["matched"])
        and int(g["tie_changed"]) == int(updated != cells["rule"]["selection"])
        and int(g["top_ties"]) == len(law(scores, rule)),
        "group row",
    )
    return cells, updated


def distribution(mass, reported):
    n = sum(mass.values())
    require(
        {str(k): v for k, v in mass.items() if v} == reported["win_count_units"]
        and reported["denominator"] == n,
        "win count distribution",
    )
    counts = sorted(mass.elements())
    require(reported["median_wins"] == counts[(n - 1) // 2], "median")
    for value, k in (
        (mass[0], "zero"),
        (n - mass[0], "at_least_one"),
        (sum(mass[j] for j in mass if j >= 5), "at_least_five"),
    ):
        equal(100 * value / n, reported[k + "_percent"], "risk " + k)


def verify_rates(name, cells, wins, reported, rows, runs, charges):
    m = len(cells)
    sites = wins.shape[-1]
    totals = wins.sum(axis=2)
    a = np.array([r[name]["entry"] for r in cells])
    b = np.array([r[name]["selection"] for r in cells])
    avail = [r[name]["available"] for r in cells]
    hindsight = np.array([np.mean(row) for row in avail])
    ceiling_mass = Counter()
    for row in avail:
        for x in row:
            ceiling_mass[x] += UNITS // len(row)
    distribution(ceiling_mass, reported["any_candidate"])
    for weight, k in ((a, "single"), (b, "deployed")):
        mass = Counter()
        for x, p in zip(totals.flat, weight.flat, strict=True):
            mass[int(x)] += int(p)
        distribution(mass, reported[k])
    expected = (a * totals).sum(axis=1) / (4 * UNITS)
    selected = (b * totals).sum(axis=1) / UNITS
    for series, k, key in (
        (expected, "single_", "single"),
        (selected, "", "rate"),
        (hindsight, "hindsight_", "hindsight"),
    ):
        rate = 100 * series / sites
        equal(rate.mean(), reported[key + "_percent"], name + " rate")
        equal(rate, reported[k + "group_percent"], name + " group rates")
        equal(rate, [float(r[name + "_" + k + "percent"]) for r in rows], name + " group table")
    for k in ("input", "output", "unknown", "attempts"):
        cost = sum(int(r[k]) * int(w) for r, w in zip(runs, a.flat, strict=True)) / (UNITS * m)
        equal(cost, charges[k], name + " costs")
    return b, expected


def permutation(cells, reported):
    """Counts via addition of shifted integer histograms."""
    options = [x["matched"]["pool"] for x in cells]
    require(reported["per_group"] == [len(g) for g in options], "assignment counts")
    observed = sum(c["rule"]["pool"][0] for c in cells)
    mass = np.ones(1, dtype=np.int64)
    for group in options:
        moved = np.zeros(len(mass) + max(group), dtype=np.int64)
        for x in group:
            moved[x : x + len(mass)] += mass
        mass = moved
    require(
        observed == reported["observed_units"]
        and int(mass[observed]) == reported["tie"]
        and int(mass[observed + 1 :].sum()) == reported["beat"]
        and int(mass.sum()) == reported["combinations"]
        and {str(i): int(mass[i]) for i in np.flatnonzero(mass)} == reported["counts"],
        "fixed-pool distribution",
    )
    equal(mass[observed:].sum() / mass.sum(), reported["tie_or_beat_fraction"], "assignment tail")


def infer(group, reported, omissions):
    """Alternative calculation of group and crossed intervals from draw multiplicities."""
    n, k = group.shape
    x = group.sum(axis=1) * 100 / (k * UNITS)
    group = group * (100 / UNITS)
    avg = x.mean()
    equal(avg, reported["effect_pp"], "effect")
    equal(x, reported["group_pp"], "paired differences")
    require(
        reported["n"] == n
        and [reported[key] for key in ("positive", "zero", "negative")]
        == [np.count_nonzero(x > 0), np.count_nonzero(x == 0), np.count_nonzero(x < 0)],
        "signs",
    )
    if n == 1:
        require(reported["sample_sd_pp"] is None, "sample variance")
    else:
        equal(np.std(x, ddof=1), reported["sample_sd_pp"], "sample deviation")
    if np.ptp(x) < 1e-12:
        require(
            reported["student_95_pp"] is None and reported["student_half_width_pp"] is None,
            "degenerate interval",
        )
    else:
        limits = stats.t.interval(0.95, df=n - 1, loc=avg, scale=stats.sem(x))
        equal(limits, reported["student_95_pp"], "Student interval")
        equal((limits[1] - limits[0]) / 2, reported["student_half_width_pp"], "precision")
    radius = math.sqrt(-math.log(0.025) * 20_000 / n)
    equal(
        np.clip([avg - radius, avg + radius], -100, 100),
        reported["hoeffding_95_pp"],
        "bounded interval",
    )
    rng = np.random.default_rng(2026121703)

    def draws(n):
        return np.array([np.bincount(r, minlength=n) for r in rng.choice(n, (10000, n))])

    row, col = draws(n), draws(k)
    for key, sample in (
        ("bootstrap", row @ x / n),
        ("crossed", ((row @ group) * col).sum(axis=1) / (n * k)),
    ):
        equal(np.percentile(sample, [2.5, 97.5]), reported[key + "_95_pp"], key)
    for dim, num, name in ((0, 1, "one_group"), (0, 2, "two_group"), (1, 1, "one_layout")):
        scores = [
            np.delete(group, omit, axis=dim).mean()
            for omit in combinations(range(group.shape[dim]), num)
            if group.shape[dim] > num
        ]
        equal(scores, reported["leave_" + name + ("s" if num == 2 else "") + "_pp"], "deletion")
        if scores:
            equal([min(scores), max(scores)], reported[name + "_range_pp"], "sensitivity range")
        else:
            require(reported[name + "_range_pp"] is None, "empty range")
    bounds = [
        avg + float(omissions[sign].sum()) * 100 / (UNITS * n * k)
        for sign in (omissions < 0, omissions > 0)
    ]
    equal(bounds, reported["interruption_bounds_pp"], "missing bounds")


def compare(plan, flat, summary, runs, panel, selection=None, tie=None):
    n = plan["quartets"]
    k = len(plan["panels"][recount.TASK]["test"])
    require(
        (n, k) == (summary["quartets"], summary["layouts"]) and len(flat["groups"]) == n,
        "dimensions",
    )
    wins = np.array(panel, dtype=np.int64).reshape(n, 8, k)
    lost = np.array([int(r["interrupted"]) for r in runs]).reshape(n, 8)
    require(lost.sum() == summary["interrupted"], "interrupted trials")
    cells, updated = zip(
        *(
            group_laws(
                i + 1,
                flat,
                runs[8 * i : 8 * i + 8],
                selection["groups"][i] if selection else None,
                tie[i] if tie else None,
            )
            for i in range(n)
        ),
        strict=True,
    )
    require(
        len(flat["weights"]) == 8 * n * len(METHODS)
        and len(flat["assignments"]) == sum(len(c[m]["pool"]) for m in METHODS for c in cells),
        "probability tables",
    )
    weights, average = {}, {}
    for name in METHODS:
        weights[name], average[name] = verify_rates(
            name,
            cells,
            wins,
            summary["methods"][name],
            flat["groups"],
            runs,
            summary["cost_per_quartet"][name],
        )
    permutation(cells, summary["allocation_distribution"])
    weights["tiebreak"] = np.array(updated)
    extra = summary["tiebreak"]
    require(
        extra["ties"] == sum(int(r["top_ties"]) > 1 for r in flat["groups"])
        and extra["changed"] == recount.total(flat["groups"], "tie_changed"),
        "validation ties",
    )
    equal(extra["uniform_percent"], summary["methods"]["rule"]["rate_percent"], "uniform ties")
    equal(
        extra["tiebreak_percent"],
        np.sum(weights["tiebreak"] * wins.sum(axis=2)) * 100 / (UNITS * n * k),
        "search score ties",
    )
    for test, left, right in (
        ("primary", "rule", "matched"),
        ("secondary", "rule", "fresh"),
        ("other_primary", "other_rule", "other_matched"),
        ("other_secondary", "other_rule", "fresh"),
        ("tie_difference", "tiebreak", "rule"),
    ):
        difference = weights[left] - weights[right]
        delta = (difference[:, :, None] * wins).sum(axis=1)
        if left == "tiebreak":
            reported = extra["contrast"]
        else:
            reported = summary["contrasts"][test]
            require((left, right) == (reported["left"], reported["right"]), "contrast name")
            before = np.mean(average[left] - average[right]) * 100 / k
            equal(before, reported["before_selection_pp"], "allocation contribution")
            equal(
                delta.mean() * 100 / UNITS - before,
                reported["selection_change_pp"],
                "selection contribution",
            )
        infer(delta, reported, difference * lost)
        equal(
            reported["group_pp"], [float(r[test + "_pp"]) for r in flat["groups"]], "group contrast"
        )
    return summary["contrasts"]["primary"]["effect_pp"]


def rehearsal():
    groups = []
    for i, first in enumerate(["fresh", "wrist", "fresh", "wrist"]):
        arm = list(recount.ARMS)
        groups.append(
            {
                "repetition": i + 1,
                "seed": 1116 + i,
                "block": 1,
                "order": arm if first == "fresh" else arm[::-1],
            }
        )
    return {
        "quartets": 1,
        "slots": 5,
        "checkpoints": [3, 5],
        "groups": groups,
        "panels": {
            recount.TASK: {
                "search": [0, 2, 43, 6, 8, 9, 10, 11],
                "validation": [4, 5],
                "test": [20, 21],
            }
        },
    }


def check(root, *, demo=False):
    flat, summary, history = recount.load(root if demo else root / "results")
    if demo:
        require(not history and summary["study"] == "quartet-rehearsal", "rehearsal only")
        plan, allocation, selection, tie = rehearsal(), None, None, None
    else:
        plan, allocation, selection, tie = recount.inputs(root, summary, history)
    runs, panels = recount.reconstruct(plan, flat, summary, allocation, selection)
    effect = compare(plan, flat, summary, runs, panels, selection, tie)
    return {
        "study": summary["study"],
        "quartets": plan["quartets"],
        "assignments": len(flat["episodes"]),
        "live_requests": summary["usage"]["live_requests"],
        "primary_pp": effect,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--rehearsal", action="store_true")
    args = parser.parse_args()
    print(check(args.root, demo=args.rehearsal))


if __name__ == "__main__":
    main()
