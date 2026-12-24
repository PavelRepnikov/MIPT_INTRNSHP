"""Run the precommitted zero-request comparison after publishing the main estimates."""

import argparse
import json
import random
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path
from statistics import mean

import numpy as np

from collection import pool
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from study import design, estimates, register, workflow
from study.ledger import Journal
from study.rollouts import Trials

from . import diagnostics, rank_plan

ROOT = design.PROJECT / "runs" / "leader-check-v1"
SIDES = ("original", "alternative")
OUTCOMES = ("native", "lift", "milestone", "fault")
MILESTONE = {sim.PEG: "entered", sim.PROCEDURAL: "aligned", sim.TOOLHANG: "assembled"}


def schedule(choices, jobs):
    """Deduplicate by immutable source within each task, preserving paired endpoints."""
    todo = []
    seen = set()
    for task in design.TASKS:
        for item in choices:
            key = item["job"]
            if jobs[key].task != task:
                continue
            a, b = (item[k]["policy"] for k in SIDES)
            if (a != b) != item["changed"] or (a != b and not (a and b)):
                raise ValueError("Inconsistent changed-leader pair")
            if a == b:
                continue
            order = list(SIDES)
            random.Random(f"leader-check/{key}").shuffle(order)
            for name in order:
                row = item[name]
                ref = task, row["policy"]
                if ref not in seen:
                    todo.append({"task": task, "job": key, **row})
                    seen.add(ref)
    return todo


def _identity(registered, *, audit):
    rank_plan.frozen()
    locked = register.verify(history=True, runtime=not audit)
    plan = logs.read(rank_plan.PLAN)
    choices = logs.read(rank_plan.CHOICES)
    commit = register.publication(rank_plan.CHOICES)
    selection = register.check_selection(logs.read(register.ROOT / "selection.json"))
    register.git("merge-base", "--is-ancestor", commit, selection + "^")
    main = json.loads((registered / "summary.json").read_text())
    if (
        choices["plan"] != logs.digest(plan)
        or choices["seal"] != main["stages"]["search"]["seal"]
        or main["study"] != design.ID
        or any(
            logs.read(register.ROOT / s / "seal.json") != main["stages"][s]["seal"]
            for s in workflow.STAGES
        )
    ):
        raise ValueError("Require the original sealed study and its completed analysis")
    jobs = {j.key: j for j in design.jobs(locked["plan"]) if j.condition in rank_plan.METHODS}
    if list(jobs) != [p["job"] for p in choices["pairs"]]:
        raise ValueError("Incomplete or reordered frozen pairs")
    todo = schedule(choices["pairs"], jobs)
    n = sum(len(plan["panels"][r["task"]]) for r in todo)
    if n > plan["max_episodes"]:
        raise ValueError("Supplementary budget exceeded")
    return (
        {
            "id": plan["study"],
            "plan": plan,
            "choice_digest": logs.digest(choices),
            "choice_commit": commit,
            "selection_commit": selection,
            "test_seal": main["stages"]["test"]["seal"],
            "jobs": todo,
            "adapter": pool.implementation(),
            "runner": records.file_hash(Path(__file__)),
            "episodes": n,
        },
        jobs,
        choices["pairs"],
        locked["simulators"],
    )


def _validate_dispatch(root, row, scenes):
    stage = root / "development"
    path = Path(row["job"]) / str(row["slot"])
    for offset in range(0, len(scenes), pool.WIDTH):
        chunk = scenes[offset : offset + pool.WIDTH]
        folder = root / "dispatch" / "development" / path / f"batch-{offset:03d}"
        batch = {
            "stage": "development",
            "key": row["job"],
            "path": str(path),
            "policy": row["policy"],
            "search": False,
            "scenes": chunk,
        }
        for seed in chunk:
            if pool.staged(folder, batch, seed) != logs.read(stage / path / f"{seed}.json"):
                raise ValueError("Development dispatch and canonical record differ")


def run(registered, *, audit):
    return collect(ROOT, *_identity(registered, audit=audit), audit=audit)


def collect(root, identity, jobs, pairs, settings, *, audit):
    """Run a separate sealed panel of development policies or reconstruct it read-only."""
    if not root.exists():
        if audit:
            raise FileNotFoundError(root)
        root.mkdir(parents=True)
        logs.write(
            root / "manifest.json",
            {
                "identity": identity,
                "created": records.now(),
                "revision": register.git("rev-parse", "HEAD").decode().strip(),
            },
        )
    with logs.locked(root):
        manifest = logs.read(root / "manifest.json")
        if manifest["identity"] != identity:
            raise ValueError("Different supplementary study")
        journal = Journal(root / "development", logs.digest(manifest), readonly=audit)
        timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
        executor = Trials if journal.readonly else pool.SceneTrials
        cases = []
        with (
            timer as clock,
            closing(executor(journal, settings, clock.checkpoint if clock else None)) as trials,
        ):
            for i, item in enumerate(identity["jobs"], 1):
                task = item["task"]
                scenes = identity["plan"]["panels"][task]
                key = item["job"]
                src = sandbox.load_source(workflow.program_path(register.ROOT, key, item["slot"]))
                if sandbox.identifier(src) != item["policy"]:
                    raise ValueError(f"Different source {key}")
                path = journal.path / key / str(item["slot"])
                rows = trials.score(path, jobs[key], scenes, src)
                _validate_dispatch(root, item, scenes)
                cases.extend({**item, **r} for r in rows)
                if not journal.readonly:
                    print(
                        f"Development {i}/{len(identity['jobs'])} {key} {item['slot']}", flush=True
                    )
        time = logs.read(journal.path / "timing.json")
        if (
            time["running"]
            or len(cases) != identity["episodes"]
            or trials.counts["episodes"] + trials.counts["lost_attempts"] != identity["episodes"]
        ):
            raise ValueError("Incomplete development ledger")
        evidence = {"cases": cases, "counts": dict(trials.counts), "timing": time}
        receipt = journal.finish(evidence)
    return (
        pairs,
        cases,
        {
            "seal": receipt,
            "counts": dict(trials.counts),
            "timing": time,
            "policies": len(identity["jobs"]),
            "episodes": len(cases),
            "requests": 0,
            "code_revision": manifest["revision"],
        },
    )


def measure(task, trials):
    lift = "frame_lifted" if task == sim.TOOLHANG else "lifted"
    return {
        "native": sum(t["outcome"] == "success" for t in trials),
        "lift": sum(lift in t["events"] for t in trials),
        "milestone": sum(MILESTONE[task] in t["events"] for t in trials),
        "fault": sum(t["outcome"] in evaluation.ERRORS for t in trials),
    }


def comparisons(pairs, cases, panels):
    values = {(c["task"], c["policy"], c["scene"]): c for c in cases}
    if len(cases) != len(values):
        raise ValueError("Repeated development execution")
    used = set()
    result = []
    for p in pairs:
        task, _, method = p["job"].split("/")
        n = len(panels[task])
        row = {
            "job": p["job"],
            "task": task,
            "method": method,
            "repetition": p["repetition"],
            "changed": p["changed"],
            "layouts": n,
        }
        for side in SIDES:
            choice = p[side]
            row[f"{side}_slot"] = choice["slot"]
            row[f"{side}_policy"] = choice["policy"]
            if p["changed"]:
                keys = [(task, choice["policy"], s) for s in panels[task]]
                used.update(keys)
                outcomes = measure(task, [values[k] for k in keys])
            else:
                outcomes = dict.fromkeys(OUTCOMES)
            row.update({f"{side}_{k}": v for k, v in outcomes.items()})
        for metric in OUTCOMES:
            row[metric + "_delta_pp"] = (
                100 * (row[f"alternative_{metric}"] - row[f"original_{metric}"]) / n
                if p["changed"]
                else 0.0
            )
        result.append(row)
    if used != set(values):
        raise ValueError("Unexpected extra development episodes")
    return result


def estimate(d):
    x = np.array(d, float)
    avg, lo, hi, fixed = estimates.interval(x)
    omit = [np.delete(x, i).mean() for i in range(len(x))] if len(x) > 1 else []
    return {
        "n": len(d),
        "effect_pp": float(avg),
        "paired_95_pp": [float(lo), float(hi)],
        "constant": bool(fixed),
        "blocks_pp": d,
        "leave_one_out_pp": [float(min(omit)), float(max(omit))] if omit else None,
        "wins": sum(v > 0 for v in d),
        "ties": sum(v == 0 for v in d),
        "losses": sum(v < 0 for v in d),
    }


def summarize(rows):
    results = {}
    for label in ("ManiSkill", *design.TASKS):
        tasks = design.PRIMARY if label == "ManiSkill" else (label,)
        group = [r for r in rows if r["task"] in tasks]
        n = Counter(r["repetition"] for r in group)
        if sorted(n) != list(range(1, len(n) + 1)) or set(n.values()) != {2 * len(tasks)}:
            raise ValueError("Missing or repeated matched block")
        arm_counts = {}
        for method in rank_plan.METHODS:
            arm = [r for r in group if r["method"] == method]
            changed = [r for r in arm if r["changed"]]
            arm_counts[method] = {
                "n": len(arm),
                "different": len(changed),
                "different_layout_pairs": sum(r["layouts"] for r in changed),
                "native_contribution_pp": sum(r["native_delta_pp"] for r in arm) / len(group),
                **{
                    f"{side}_{key}": sum(r[f"{side}_{key}"] for r in changed)
                    for side in SIDES
                    for key in OUTCOMES
                },
            }
        result = {
            "n_jobs": len(group),
            "different": sum(r["changed"] for r in group),
            "arms": arm_counts,
        }
        for metric in OUTCOMES:
            result[metric] = estimate(
                [
                    mean(r[metric + "_delta_pp"] for r in group if r["repetition"] == k)
                    for k in sorted(n)
                ]
            )
        results[label] = result
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "audit", "export"))
    parser.add_argument(
        "--registered", type=Path, default=rank_plan.HERE / "results" / "registered"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    pairs, cases, usage = run(args.registered, audit=args.action != "run")
    rows = comparisons(pairs, cases, logs.read(rank_plan.PLAN)["panels"])
    result = {"study": "leader-check-v1", "usage": usage, "contrasts": summarize(rows)}
    if args.action == "export":
        if not args.output:
            parser.error("Choose a new --output folder")
        args.output.mkdir(parents=True)
        diagnostics._json(args.output / "summary.json", result)
        diagnostics._csv(args.output / "pairs.csv", rows)
        if cases:
            diagnostics._csv(
                args.output / "trials.csv",
                [{**r, "events": json.dumps(r["events"], sort_keys=True)} for r in cases],
            )
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
