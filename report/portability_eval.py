"""Evaluate the previously chosen winners on further starts, with no reselection."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

import numpy as np

from collection import pool
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from study import design, register

from . import check_main, diagnostics, portability_plan, race_plan, rank_eval, rank_plan
from .check_main import require
from .portability_plan import KITS, PEG, PLAN, ROOT, RULES, SEED, SIDES, SITES


def run(plan, *, audit):
    race_plan.frozen()
    lock = register.verify(history=True, runtime=not audit)
    commit = register.publication(PLAN)
    selection = register.check_selection(logs.read(register.SELECTION))
    register.git("merge-base", "--is-ancestor", selection, commit + "^")
    identity = {
        "id": plan["study"],
        "plan": plan,
        "plan_commit": commit,
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "collector": records.file_hash(Path(rank_eval.__file__)),
        "jobs": plan["schedule"],
        "episodes": plan["episodes"],
    }
    jobs = {
        j.key: j
        for j in design.jobs(lock["plan"])
        if j.task in design.PRIMARY and j.condition in rank_plan.METHODS
    }
    return rank_eval.collect(ROOT, identity, jobs, plan["choices"], lock["simulators"], audit=audit)


def coverage(plan, cases, usage):
    expected = [
        (r["task"], r["job"], r["slot"], r["policy"], s)
        for r in plan["schedule"]
        for s in plan["panels"][r["task"]]
    ]
    actual = [(r["task"], r["job"], r["slot"], r["policy"], r["scene"]) for r in cases]
    require(
        actual == expected and len({(t, p, s) for t, _, _, p, s in actual}) == len(cases),
        "assignment order and uniqueness",
    )
    n = len(cases)
    outcomes = Counter(r["outcome"] for r in cases)
    steps = sum(r["steps"] for r in cases)
    lost = outcomes["interrupted"]
    counts = usage["counts"]
    require(
        n == plan["episodes"] == usage["episodes"] == usage["seal"]["count"]
        and not usage["seal"]["pending"]
        and not usage["requests"]
        and usage["policies"] == len(plan["schedule"])
        and outcomes.keys()
        <= {"success", "truncated", "terminated", "step_limit", "interrupted", *evaluation.ERRORS}
        and all(
            0 <= r["steps"] <= sim.HORIZONS[r["task"]]
            and (r["outcome"] != "interrupted" or r["steps"] == 0)
            and (r["outcome"] != "success" or r["steps"] > 0)
            for r in cases
        )
        and counts.get("lost_attempts", 0) == lost
        and counts["episodes"] == n - lost
        and counts["native"] == outcomes["success"]
        and counts["actions"] == steps
        and counts["state_hashes"] == steps + n - lost,
        "transfer accounting",
    )


def evaluate(plan, cases):
    """Attach the same recorded bit to every use of a program and layout."""
    observed = {(r["task"], r["policy"], r["scene"]): r["outcome"] for r in cases}
    require(len(observed) == len(cases), "unique execution")
    choices = {(r["job"], r["screen"], r["rule"]): r for r in plan["choices"]}
    require(len(choices) == len(plan["choices"]), "unique decision")
    result = []
    for (job, side, _), row in choices.items():
        control = choices[job, side, "two"]
        task = row["task"]
        program = row["policy"]
        base = control["policy"]
        scores = []
        delta = []
        missing = []
        for scene in plan["panels"][task]:
            a = observed[task, program, scene]
            b = observed[task, base, scene]
            scores.append(int(a == "success"))
            delta.append(scores[-1] - int(b == "success"))
            if a == "interrupted":
                missing.append((scene, program, 1))
            if b == "interrupted":
                missing.append((scene, base, -1))
        result.append(
            {
                **row,
                "different": program != base,
                "scores": np.array(scores),
                "delta": np.array(delta),
                "missing": missing,
            }
        )
    return result


def direct_bounds(rows, scenes, difference, n):
    """A lost physical run has a single unknown bit even when reused by many choices."""
    coefficients = Counter()
    for r in rows:
        for scene, source, sign in r["missing"]:
            if scenes is None or scene in scenes:
                coefficients[r["task"], source, scene] += sign
    return [
        100 * (difference + sum(bound(v, 0) for v in coefficients.values())) / n
        for bound in (min, max)
    ]


def group(rows, *, positions=None, scenes=None):
    """Aggregate complete matched searches. Preserve both directions and all zero rows."""
    reps = sorted({r["repetition"] for r in rows})
    mask = slice(None) if positions is None else positions
    summary = {}
    for rule in RULES:
        choices = [r for r in rows if r["rule"] == rule]
        counts = Counter(r["repetition"] for r in choices)
        require(len(set(counts.values())) == 1 and sorted(counts) == reps, "matched searches")
        wins = sum(int(r["scores"][mask].sum()) for r in choices)
        delta = np.stack([r["delta"][mask] for r in choices])
        gain, loss = int((delta > 0).sum()), int((delta < 0).sum())
        n = delta.size
        data = {
            "wins": wins,
            "n": n,
            "percent": 100 * wins / n,
            "different": sum(r["different"] for r in choices),
            "gain": gain,
            "loss": loss,
        }
        if rule != "two":
            require(wins - summary["two"]["wins"] == gain - loss, "gain minus loss")
            blocks = [
                100
                * mean(int(r["delta"][mask].sum()) for r in choices if r["repetition"] == k)
                / delta.shape[1]
                for k in reps
            ]
            data["minus_two"] = rank_eval.estimate(blocks)
            data["missing_bounds_pp"] = direct_bounds(choices, scenes, gain - loss, n)
        summary[rule] = data
    return summary


def method_differences(rows):
    results = {}
    for rule in RULES:
        totals = Counter()
        for r in rows:
            if r["rule"] == rule:
                totals[r["repetition"], r["method"]] += int(r["scores"].sum())
        # Two tasks and two directions per method, with 200 layouts apiece.
        by_rep = [
            100 * (totals[k, "phase"] - totals[k, "fresh"]) / (4 * SITES) for k in range(1, 31)
        ]
        data = {"phase_minus_fresh": rank_eval.estimate(by_rep)}
        if rule == "two":
            original = by_rep
        else:
            data["change"] = rank_eval.estimate(
                [a - b for a, b in zip(by_rep, original, strict=True)]
            )
        results[rule] = data
    return results


def bootstrap(plan, rows, draws=10000):
    """Vary whole repetitions, peg resets and groups of ten resets per kit shape."""
    contrasts = RULES[1:]
    peg = np.zeros((len(contrasts), 30, SITES), dtype=np.int64)
    kits = np.zeros_like(peg)
    shapes = np.array([b["shape"] for b in plan["boards"]])
    for row in rows:
        if row["rule"] in contrasts:
            matrix = peg if row["task"] == PEG else kits
            matrix[contrasts.index(row["rule"]), row["repetition"] - 1] += row["delta"]
    grouped = np.stack([kits[:, :, shapes == k].sum(axis=-1) for k in range(20)], axis=-1)
    rng = np.random.default_rng(SEED + 1)

    def weights(n):
        return np.bincount(rng.integers(n, size=n), minlength=n)

    samples = np.empty((draws, len(contrasts)), dtype=np.int64)
    for i in range(draws):
        reps, layouts, boards = weights(30), weights(SITES), weights(20)
        samples[i] = (peg @ layouts + grouped @ boards) @ reps
    denominator = 30 * len(rank_plan.METHODS) * len(SIDES) * len(design.PRIMARY) * SITES
    ranges = np.percentile(100 * samples / denominator, [2.5, 97.5], axis=0)
    return {
        "draws": draws,
        "seed": SEED + 1,
        "paired_95_pp": {name: v.tolist() for name, v in zip(contrasts, ranges.T, strict=True)},
    }


def tabulate(rows):
    decisions = []
    jobs = {}
    for row in rows:
        base = {k: row[k] for k in ("job", "task", "method", "repetition")}
        delta = row["delta"]
        metrics = {
            "wins": int(row["scores"].sum()),
            "gain": int((delta > 0).sum()),
            "loss": int((delta < 0).sum()),
            "missing": sum(sign == 1 for _, _, sign in row["missing"]),
        }
        item = {k: row[k] for k in ("screen", "rule", "slot", "policy", "different")}
        decisions.append({**base, **item, **metrics})
        job = jobs.setdefault(row["job"], base)
        for field, value in metrics.items():
            name = row["rule"] + "_" + field
            job[name] = job.get(name, 0) + value
    return decisions, list(jobs.values())


def analyze(plan, cases, usage):
    coverage(plan, cases, usage)
    rows = evaluate(plan, cases)
    decisions, jobs = tabulate(rows)
    require(
        Counter((r["task"], r["method"], r["repetition"], r["screen"], r["rule"]) for r in rows)
        == {
            (t, m, k, f, u): 1
            for t in design.PRIMARY
            for m in rank_plan.METHODS
            for k in range(1, 31)
            for f in SIDES
            for u in RULES
        },
        "complete matching",
    )
    estimates = {"overall": group(rows)}
    for t in design.PRIMARY:
        for m in rank_plan.METHODS:
            estimates[f"{t}/{m}"] = group([r for r in rows if (r["task"], r["method"]) == (t, m)])
    kit = [r for r in rows if r["task"] == KITS]
    boards = plan["boards"]
    require(plan["panels"][KITS] == [b["seed"] for b in boards], "kit layout order")
    for tag in ("primary", "comparison"):
        indices = [i for i, b in enumerate(boards) if b["panel"] == tag]
        require(len(indices) == SITES // 2, "kit split")
        estimates[f"kits_{tag}"] = group(
            kit, positions=indices, scenes={boards[i]["seed"] for i in indices}
        )
    estimates["omit_22_24"] = group([r for r in rows if r["repetition"] not in (22, 24)])
    highlighted = [
        x
        for x in jobs
        if (x["task"], x["method"], x["repetition"]) in ((PEG, "phase", 24), (KITS, "fresh", 22))
    ]
    return (
        {
            "study": plan["study"],
            "usage": usage,
            "estimates": estimates,
            "highlighted": highlighted,
            "methods": method_differences(rows),
            "bootstrap": bootstrap(plan, rows),
        },
        decisions,
        jobs,
    )


def export(output, plan, cases, usage):
    summary, decisions, jobs = analyze(plan, cases, usage)
    output.mkdir(parents=True, exist_ok=False)
    diagnostics._json(output / "summary.json", summary)
    diagnostics._csv(output / "decisions.csv", decisions)
    diagnostics._csv(output / "jobs.csv", jobs)
    diagnostics._csv(
        output / "trials.csv",
        [{**r, "events": json.dumps(r["events"], sort_keys=True)} for r in cases],
    )


def verify(output, plan=None):
    plan = plan if plan is not None else portability_plan.frozen()
    summary = json.loads((output / "summary.json").read_text())
    cases = check_main.rows(output / "trials.csv")
    for row in cases:
        for k in ("scene", "slot", "steps"):
            row[k] = int(row[k])
    result, choices, jobs = analyze(plan, cases, summary["usage"])
    require(result == summary, "transfer estimates")
    for name, table in (("decisions", choices), ("jobs", jobs)):
        expected = [{k: str(v) for k, v in row.items()} for row in table]
        require(check_main.rows(output / f"{name}.csv") == expected, f"transfer {name}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "export", "verify"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(args.output) != (args.action != "run"):
        parser.error("--output is required for export and verify only")
    plan = portability_plan.frozen()
    if args.action == "verify":
        usage = verify(args.output, plan)["usage"]
    else:
        _, cases, usage = run(plan, audit=args.action == "export")
        if args.action == "export":
            export(args.output, plan, cases, usage)
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
