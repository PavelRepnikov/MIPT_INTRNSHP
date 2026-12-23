"""Paired inference over randomized search histories. Scenes are nested measurements."""

from collections import Counter, defaultdict
from itertools import combinations

from discovery.design import check
from retention.analysis import aggregate, compare, metrics

from . import archive, plan

ARMS = plan.ARMS
TASKS = archive.TASKS
BOTH = "paired_minus_standard"
LABELS = (*TASKS, "all")


def groups(rows):
    for task in LABELS:
        yield task, [x for x in rows if task == "all" or x["task"] == task]


def contrasts(data, index):
    for path in data["order"]:
        unit = data["units"][path]
        choices = data["picks"][path]["new"]
        for comparison, a, b in (
            (BOTH, choices["standard"], choices["paired"]),
            ("standard_minus_B", "B.0", choices["standard"]),
            ("paired_minus_B", "B.0", choices["paired"]),
        ):
            left = index.get((path, "test", a), [])
            right = index.get((path, "test", b), [])
            check(bool(left) == bool(a) and bool(right) == bool(b), "test policies")
            for metric in metrics(unit["task"]):
                yield {
                    "unit": path,
                    "task": unit["task"],
                    "case": unit["case"],
                    "repeat": unit["repeat"],
                    "comparison": comparison,
                    "metric": metric,
                    "before": a,
                    "after": b,
                    **compare(left, right, metric, plan.SIZES["test"]),
                }


def totals(pairs):
    by = defaultdict(list)
    for row in pairs:
        by[row["comparison"], row["metric"]].append(row)
    for (name, metric), rows in by.items():
        for label, subset in groups(rows):
            if not subset or (label == "all" and len({r["task"] for r in subset}) < 2):
                continue
            delta = [r["candidate"] - r["base"] for r in subset]
            yield {
                "task": label,
                "comparison": name,
                "metric": metric,
                "units": len(subset),
                **aggregate(subset),
                "positive": sum(d > 0 for d in delta),
                "tied": delta.count(0),
                "negative": sum(d < 0 for d in delta),
                "without_one_min": min(sum(delta) - x for x in delta),
                "without_one_max": max(sum(delta) - x for x in delta),
            }


def assignments(units):
    """Sets of units in which the first stream C-E-G receives paired evidence."""
    ids = [[k for k, u in units.items() if u["task"] == task] for task in TASKS]
    check(list(map(len, ids)) == [5, 5], "balanced tasks")
    for n in (2, 3):
        for one in combinations(ids[0], n):
            for two in combinations(ids[1], 5 - n):
                yield frozenset((*one, *two))


def randomization(units, observed):
    """Enumerate the conditional reference distribution including the observed assignment."""
    actual = frozenset(k for k, u in units.items() if u["pairs"][0]["names"]["paired"] == "C")
    allocation = list(assignments(units))
    check(
        actual in allocation and len(allocation) == len(set(allocation)) == 200, "assignment space"
    )
    check(set(observed) == set(units), "one measured change per search")
    effects = [
        sum(d if (k in alt) == (k in actual) else -d for k, d in observed.items())
        for alt in allocation
    ]
    count = Counter(effects)
    estimate = sum(observed.values())
    check(count == Counter(-x for x in effects) and estimate in count, "complement symmetry")
    extreme = sum(abs(x) >= abs(estimate) for x in effects)
    return {
        "units": len(observed),
        "paired_first": sorted(actual),
        "observed": estimate,
        "distribution": {str(x): count[x] for x in sorted(count)},
        "allocations": len(effects),
        "extreme": extreme,
        "two_sided_p": extreme / len(effects),
    }


def primary(units, rows, registered):
    selected = {r["unit"]: r for r in rows if r["metric"] == "success" and r["comparison"] == BOTH}
    scores = aggregate(list(selected.values()))
    expected = {
        "standard": scores["base"],
        "paired": scores["candidate"],
        "gain": scores["gains"],
        "loss": scores["losses"],
        "n": scores["n"],
    }
    check(expected == registered["primary"], "primary estimator")
    for k, item in selected.items():
        counts = registered["by_unit"][k]["new"]
        check(
            (item["base"], item["candidate"], item["gains"], item["losses"])
            == (counts["standard"], counts["paired"], counts["gain"], counts["loss"]),
            "individual matched totals",
        )
    observed = {k: item["candidate"] - item["base"] for k, item in selected.items()}
    return {**scores, "differences": observed, "assignment_test": randomization(units, observed)}
