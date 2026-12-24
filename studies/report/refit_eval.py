"""Run or audit the separate, zero-request development measurement ablation."""

import argparse
import json
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path

from collection import pool
from evaluator import sandbox
from experiments import records
from search import evaluation, logs
from study import design, register
from study.ledger import Journal
from study.rollouts import Trials

from . import diagnostics, rank_eval, rank_plan, refit_plan
from .refit_plan import MASKS, PLAN, ROOT, TASK

HIDDEN = tuple(name for name in MASKS if name != "full")


def intervention(root, item):
    _, src = refit_plan.read(root, item["job"], item["source_slot"])
    masked = refit_plan.variants(src)[item["condition"]]
    if sandbox.identifier(src) != item["original"] or sandbox.identifier(masked) != item["policy"]:
        raise ValueError("Unexpected ablation source")
    return masked


def compact(item, row, path):
    trace = logs.read(path / f"{row['scene']}.json")
    missing = row["outcome"] == "interrupted"
    if missing != (trace == {"interrupted": True}):
        raise ValueError("Unaccounted loss")
    return {
        "policy": item["policy"],
        "scene": row["scene"],
        "outcome": row["outcome"],
        "steps": row["steps"],
        "actions_sha256": None if missing else logs.digest(trace["episode"]["actions"]),
        "lift": "lifted" in row["events"],
        "entry": "entered" in row["events"],
        "native": row["outcome"] == "success",
        "fault": row["outcome"] in evaluation.ERRORS,
        "lost": missing,
    }


def run(*, audit):
    refit_plan.frozen()
    plan = logs.read(PLAN)
    lock = register.verify(history=True, runtime=not audit)
    commit = register.publication(PLAN)
    selection = register.check_selection(logs.read(register.SELECTION))
    register.git("merge-base", "--is-ancestor", selection, commit + "^")
    register.publication(Path(__file__).resolve())
    identity = {
        "id": refit_plan.ID,
        "plan": plan,
        "plan_commit": commit,
        "selection_commit": selection,
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "dispatch_checker": records.file_hash(Path(rank_eval.__file__)),
    }
    jobs = {j.key: j for j in design.jobs(lock["plan"]) if j.task == TASK}
    if not ROOT.exists():
        if audit:
            raise FileNotFoundError(ROOT)
        ROOT.mkdir(parents=True)
        logs.write(
            ROOT / "manifest.json",
            {
                "identity": identity,
                "created": records.now(),
                "revision": register.git("rev-parse", "HEAD").decode().strip(),
            },
        )
    with logs.locked(ROOT):
        manifest = logs.read(ROOT / "manifest.json")
        if manifest["identity"] != identity:
            raise ValueError("Different intervention or runner")
        stage = ROOT / "development"
        journal = Journal(stage, logs.digest(manifest), readonly=audit)
        timer = nullcontext() if journal.readonly else records.ActiveTimer(stage)
        executor = Trials if journal.readonly else pool.SceneTrials
        cases = []
        scenes = plan["panels"][TASK]
        schedule = plan["schedule"]
        with (
            timer as clock,
            closing(
                executor(journal, lock["simulators"], clock.checkpoint if clock else None)
            ) as trials,
        ):
            for item in schedule:
                key = item["job"]
                src = intervention(register.ROOT, item)
                path = stage / key / str(item["slot"])
                rows = trials.score(path, jobs[key], scenes, src)
                rank_eval._validate_dispatch(ROOT, item, scenes)
                cases.extend(compact(item, r, path) for r in rows)
                if not journal.readonly:
                    print(f"Development {item['slot']}/{len(schedule)} {key}", flush=True)
        timing = logs.read(stage / "timing.json")
        if (
            timing["running"]
            or len(cases) != plan["episodes"]
            or trials.counts["episodes"] + trials.counts["lost_attempts"] != plan["episodes"]
        ):
            raise ValueError("Incomplete development ledger")
        evidence = {"cases": cases, "counts": dict(trials.counts), "timing": timing}
        seal = journal.finish(evidence)
    return cases, {
        "seal": seal,
        "counts": dict(trials.counts),
        "timing": timing,
        "policies": len(schedule),
        "episodes": len(cases),
        "requests": 0,
        "code_revision": manifest["revision"],
    }


def compare(plan, cases):
    """Reuse exact identities. Never select the better outcome after seeing a layout."""
    values = {(r["policy"], r["scene"]): r for r in cases}
    assigned = set()
    scenes = plan["panels"][TASK]
    if len(cases) != len(values) or len(set(scenes)) != len(scenes):
        raise ValueError("Duplicate execution or layout")
    rows = []
    for program in plan["programs"]:
        base = program["conditions"]["full"]
        for condition, policy in program["conditions"].items():
            counts = Counter()
            for scene in scenes:
                assigned.add((policy, scene))
                if (policy, scene) not in values or (base, scene) not in values:
                    raise ValueError("Missing assignment")
                a, b = values[base, scene], values[policy, scene]
                for metric in ("native", "fault", "lift", "entry", "lost"):
                    counts[metric] += int(b[metric])
                counts["full_only"] += int(a["native"] and not b["native"])
                counts["masked_only"] += int(b["native"] and not a["native"])
                counts["loss_to_fault"] += int(a["native"] and b["fault"])
                counts["loss_to_missing"] += int(a["native"] and b["lost"])
                both = not (a["lost"] or b["lost"])
                counts["comparable"] += int(both)
                counts["action_change"] += int(both and a["actions_sha256"] != b["actions_sha256"])
            rows.append(
                {
                    "job": program["job"],
                    "method": program["job"].split("/")[-1],
                    "repetition": program["repetition"],
                    "role": program["role"],
                    "slot": program["slot"],
                    "condition": condition,
                    "policy": policy,
                    "changed": policy != base,
                    "assigned": len(scenes),
                    **counts,
                }
            )
    if set(values) != assigned:
        raise ValueError("Unplanned execution")
    return rows


def summarize(rows):
    by_key = {(r["role"], r["method"], r["repetition"], r["condition"]): r for r in rows}
    reps = sorted({r["repetition"] for r in rows})
    sizes = {r["assigned"] for r in rows}
    if (
        len(rows) != len(by_key)
        or len(sizes) != 1
        or reps != list(range(1, len(reps) + 1))
        or any(
            ("selected", arm, rep, c) not in by_key
            for arm in rank_plan.METHODS
            for rep in reps
            for c in MASKS
        )
    ):
        raise ValueError("Incomplete or repeated matched block")
    n = sizes.pop()
    result = {}
    for method in rank_plan.METHODS:
        arm = {}
        for c in MASKS:
            group = [by_key["selected", method, rep, c] for rep in reps]
            keys = (
                "assigned",
                "changed",
                "native",
                "fault",
                "lift",
                "entry",
                "lost",
                "full_only",
                "masked_only",
                "loss_to_fault",
                "loss_to_missing",
                "comparable",
                "action_change",
            )
            arm[c] = {k: sum(r[k] for r in group) for k in keys}
            if c != "full":
                arm[c]["full_minus_hidden"] = rank_eval.estimate(
                    [100 * (r["full_only"] - r["masked_only"]) / n for r in group]
                )
        result[method] = arm
    result["difference_of_changes"] = {}
    for c in HIDDEN:
        effects = [result[arm][c]["full_minus_hidden"]["blocks_pp"] for arm in rank_plan.METHODS]
        result["difference_of_changes"][c] = rank_eval.estimate(
            [x - y for x, y in zip(*effects, strict=True)]
        )
    parents = []
    for r in rows:
        if r["role"] != "parent":
            continue
        counterpart = by_key["selected", r["method"], r["repetition"], r["condition"]]
        if (
            r["method"] != "phase"
            or r["job"] != counterpart["job"]
            or r["slot"] >= counterpart["slot"]
        ):
            raise ValueError("Parent comparison from a different search")
        parents.append(
            {
                "job": r["job"],
                "condition": r["condition"],
                "parent_slot": r["slot"],
                "child_slot": counterpart["slot"],
                "parent_wins": r["native"],
                "child_wins": counterpart["native"],
                "change": counterpart["native"] - r["native"],
                "assigned_per_program": n,
            }
        )
    if any(v != len(MASKS) for v in Counter(p["job"] for p in parents).values()):
        raise ValueError("Incomplete parent comparison")
    return result, parents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "audit", "export"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.action == "export") != bool(args.output):
        parser.error("--output is required for export only")
    cases, usage = run(audit=args.action != "run")
    print(json.dumps(usage, indent=2))
    if args.action == "export":
        rows = compare(logs.read(PLAN), cases)
        contrasts, parents = summarize(rows)
        args.output.mkdir(parents=True)
        diagnostics._csv(args.output / "trials.csv", cases)
        diagnostics._csv(args.output / "programs.csv", rows)
        diagnostics._csv(args.output / "parents.csv", parents)
        diagnostics._json(
            args.output / "summary.json",
            {
                "study": refit_plan.ID,
                "usage": usage,
                "contrasts": contrasts,
            },
        )


if __name__ == "__main__":
    main()
