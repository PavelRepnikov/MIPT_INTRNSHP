"""Evaluate the frozen choice of continuation using the existing transfer experiment."""

import argparse
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from study import register

from . import branch_plan, diagnostics, portability_eval, portability_plan
from .branch_plan import BRANCH, METHODS
from .check_main import require, rows
from .portability_plan import PEG, SIDES, SITES

TRANSFER = portability_plan.PLAN.parent / "results"
POSITIONS = SITES * len(SIDES)
RULES = ("two", "race")
COSTS = ("input_tokens", "output_tokens", "simulator_calls")


def distribution(differences, edits):
    """Integer sums over all equally likely subsets. Preserve multiplicities and ties."""
    require(0 <= edits <= len(differences), "subset size")
    counts = [Counter({0: 1})] + [Counter() for _ in range(edits)]
    for i, d in enumerate(differences):
        for take in range(min(i + 1, edits), 0, -1):
            counts[take].update({s + d: n for s, n in counts[take - 1].items()})
    result = counts[edits]
    require(result.total() == comb(len(differences), edits), "allocation count")
    return result


def combine(a, b):
    out = Counter()
    for x, u in a.items():
        for y, v in b.items():
            out[x + y] += u * v
    return out


def attach(choices):
    """The allocation has already been made and committed before reading any scores."""
    results = register.publication(TRANSFER / "trials.csv")
    register.git(
        "merge-base", "--is-ancestor", register.publication(branch_plan.CHOICES), results + "^"
    )
    plan = portability_plan.frozen()
    portability_eval.verify(TRANSFER, plan)
    jobs = {p["job"]: p for p in rows(TRANSFER / "jobs.csv")}
    costs = defaultdict(Counter)
    for p in rows(branch_plan.PROPOSALS):
        if p["job"] in jobs:
            for field in COSTS:
                costs[p["job"]][field] += int(p[field])
            costs[p["job"]]["slots"] += 1
    lost = defaultdict(list)
    for p in rows(TRANSFER / "trials.csv"):
        if p["outcome"] == "interrupted":
            lost[p["task"], p["policy"]].append(int(p["scene"]))
    missing = defaultdict(list)
    for c in plan["choices"]:
        key = c["task"], c["policy"]
        for scene in lost[key]:
            missing[c["job"], c["rule"]].append((*key, scene))
    data = []
    for r in choices:
        row = dict(r)
        for arm in METHODS:
            key = row[arm + "_job"]
            j = jobs.pop(key)
            require(
                j["task"] == r["task"]
                and int(j["repetition"]) == r["repetition"]
                and j["method"] == arm
                and costs[key]["slots"] == 10,
                "matched transfer and generation budgets",
            )
            for field in COSTS:
                row[arm + "_" + field] = costs[key][field]
            for rule in RULES:
                require(len(missing[key, rule]) == int(j[rule + "_missing"]), "missing outcomes")
                row[arm + "_" + rule] = int(j[rule + "_wins"])
                if arm == row["phase_view"]:
                    row["chosen_" + rule] = row[arm + "_" + rule]
        data.append(row)
    require(not jobs, "every job has a branch")
    return data, missing


def weights(data, view):
    """Use one denominator across tasks, including after dropping complete repetitions."""
    tasks = Counter(r["task"] for r in data)
    n = len({r["repetition"] for r in data})
    require(
        n > 0
        and all(k == n for k in tasks.values())
        and len({(r["task"], r["repetition"]) for r in data}) == len(data),
        "one pair per task and repetition",
    )
    m = Counter(r["task"] for r in data if r[view] == "phase")
    return n, m


def advantage(data, rule, view, missing):
    """Accumulate each missing execution's signed coefficient once over all its uses."""
    n, m = weights(data, view)
    delta = 0
    unknown = Counter()
    for r in data:
        w = n * (r[view] == "phase") - m[r["task"]]
        delta += w * (r["phase_" + rule] - r["fresh_" + rule])
        for method, sign in (("phase", 1), ("fresh", -1)):
            for event in missing.get((r[method + "_job"], rule), ()):
                unknown[event] += sign * w
    scale = 100 / (n * POSITIONS * len(data))
    return {
        "effect_pp": delta * scale,
        "missing_bounds_pp": [
            (delta + sum(fn(0, v) for v in unknown.values())) * scale for fn in (min, max)
        ],
    }


def summarize(data, rule, missing, view="phase_view"):
    n, m = weights(data, view)
    stats = {}
    for field in (rule, *COSTS):
        phase = sum(r["phase_" + field] for r in data)
        fresh = sum(r["fresh_" + field] for r in data)
        expected = (
            sum(
                m[r["task"]] * r["phase_" + field] + (n - m[r["task"]]) * r["fresh_" + field]
                for r in data
            )
            / n
        )
        stats["wins" if field == rule else field] = {
            "phase": phase,
            "fresh": fresh,
            "rule": sum(r[r[view] + "_" + field] for r in data),
            "task_preference": sum(
                r[("phase_" if r["task"] == PEG else "fresh_") + field] for r in data
            ),
            "random_mean": expected,
        }
    wins = stats["wins"]
    dist = Counter({wins["fresh"]: 1})
    for task in sorted({r["task"] for r in data}):
        d = [r["phase_" + rule] - r["fresh_" + rule] for r in data if r["task"] == task]
        dist = combine(dist, distribution(d, m[task]))
    comparison = advantage(data, rule, view, missing)
    positions = POSITIONS * len(data)
    require(
        wins["rule"] in dist
        and sum(v * k for k, v in dist.items()) / dist.total() == wins["random_mean"]
        and abs(100 * (wins["rule"] - wins["random_mean"]) / positions - comparison["effect_pp"])
        < 1e-10,
        "exact allocation reference",
    )
    omit = [
        advantage([r for r in data if r["repetition"] != k], rule, view, missing)["effect_pp"]
        for k in sorted({r["repetition"] for r in data})
    ]
    return {
        "positions": positions,
        "pairs": len(data),
        "phase_choices": m.total(),
        **stats,
        **comparison,
        "omit_one_pp": [min(omit), max(omit)],
        "allocations": {
            "total": dist.total(),
            "below_rule": sum(v for k, v in dist.items() if k < wins["rule"]),
            "equal": dist[wins["rule"]],
            "above_rule": sum(v for k, v in dist.items() if k > wins["rule"]),
        },
    }


def analyze(data, missing):
    omit = sorted({r["repetition"] for r in data if r["different"]})
    groups = {
        **{t: [r for r in data if r["task"] == t] for t in sorted({r["task"] for r in data})},
        "all": data,
        "matched": [r for r in data if r["repetition"] not in omit],
    }
    return {
        "omitted_from_matched": omit,
        **{
            u: {
                **{k: summarize(v, u, missing) for k, v in groups.items()},
                "fresh_view": summarize(data, u, missing, "fresh_view"),
            }
            for u in RULES
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=BRANCH / "results")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data, missing = attach(branch_plan.verify())
    summary = analyze(data, missing)
    scores, output = args.folder / "pairs.csv", args.folder / "summary.json"
    if args.verify:
        require(
            rows(scores) == [{k: str(v) for k, v in row.items()} for row in data], "branch pairs"
        )
        require(json.loads(output.read_text()) == summary, "branch scores")
    else:
        args.folder.mkdir(parents=True, exist_ok=False)
        diagnostics._csv(scores, data)
        diagnostics._json(output, summary)
    for rule in RULES:
        v = summary[rule]["all"]
        print(rule, v["wins"], v["effect_pp"], "points vs random allocation")


if __name__ == "__main__":
    main()
