"""Evaluate the frozen, sensor-only choice between original kit controllers and backups."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from collection import pool
from evaluator import protocol, vision
from experiments import records
from search import logs
from study import design, register, workflow

from . import diagnostics, rank_eval, route_plan
from .route_plan import TASK

ROOT = design.PROJECT / "runs" / route_plan.ID
CONTRASTS = (("switch", "keep"), ("replace", "keep"), ("switch", "replace"))


def run(registered, *, audit):
    route_plan.frozen()
    frozen = logs.read(route_plan.PLAN)
    lock = register.verify(history=True, runtime=not audit)
    commitment = register.check_selection(logs.read(register.SELECTION))
    publication = register.publication(route_plan.PLAN)
    register.git("merge-base", "--is-ancestor", commitment, publication + "^")
    main = json.loads((registered / "summary.json").read_text())
    if main["study"] != design.ID or any(
        logs.read(register.ROOT / stage / "seal.json") != main["stages"][stage]["seal"]
        for stage in workflow.STAGES
    ):
        raise ValueError("Export the complete main study first")
    jobs = {j.key: j for j in design.jobs(lock["plan"]) if j.task == TASK}
    todo = rank_eval.schedule(frozen["pairs"], jobs)
    if (
        len(todo) * len(frozen["panels"][TASK]) != frozen["episodes"]
        or frozen["episodes"] > frozen["max_episodes"]
    ):
        raise ValueError("Changed development budget")
    identity = {
        "id": route_plan.ID,
        "plan": frozen,
        "plan_commit": publication,
        "selection_commit": commitment,
        "test_seal": main["stages"]["test"]["seal"],
        "jobs": todo,
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "collector": records.file_hash(Path(rank_eval.__file__)),
        "episodes": frozen["episodes"],
    }
    return rank_eval.collect(ROOT, identity, jobs, frozen["pairs"], lock["simulators"], audit=audit)


def missing_target(observation):
    """Only sensor data enters this choice. No policy is called before switching."""
    fit = vision.landmarks(observation, "piece")
    return fit is None or fit["target"] is None


def contexts(root, boards):
    for board in boards:
        seed = board["seed"]
        data = (root / "development" / TASK / "starts" / f"{seed}.bin").read_bytes()
        if hashlib.sha256(data[32:]).digest() != data[:32]:
            raise ValueError("Corrupt development reset")
        obs = protocol.decode(data[96:], False)
        yield {
            **board,
            "missing_target": missing_target(obs),
            "public_sha256": hashlib.sha256(data[96:]).hexdigest(),
        }


def compare(pairs, cases, boards):
    """Only changed pairs have measured outcomes. Count them once for each job using them."""
    values = {(r["policy"], r["scene"]): r for r in cases}
    if len(values) != len(cases):
        raise ValueError("Repeated development episode")
    used = set()
    rows = []
    for p in pairs:
        if not p["changed"]:
            continue
        for board in boards:
            left, right = ((p[k]["policy"], board["seed"]) for k in rank_eval.SIDES)
            used.update((left, right))
            if left == right or left not in values or right not in values:
                raise ValueError("Missing or identical backup")
            a, b = (rank_eval.measure(TASK, [values[k]]) for k in (left, right))
            by_rule = {"keep": a, "replace": b, "switch": b if board["missing_target"] else a}
            rows.append(
                {
                    "job": p["job"],
                    "repetition": p["repetition"],
                    "seed": board["seed"],
                    "missing_target": board["missing_target"],
                    "original": left[0],
                    "backup": right[0],
                    "original_outcome": values[left]["outcome"],
                    "backup_outcome": values[right]["outcome"],
                    **{
                        f"{rule}_{k}": v
                        for rule, metrics in by_rule.items()
                        for k, v in metrics.items()
                    },
                }
            )
    if set(values) != used:
        raise ValueError("Unmatched cases in development journal")
    return rows


def counts(rows, a, b, metric):
    first = [r[f"{a}_{metric}"] for r in rows]
    second = [r[f"{b}_{metric}"] for r in rows]
    diff = Counter(i - j for i, j in zip(first, second, strict=True))
    return {
        "pairs": len(rows),
        "left_total": sum(first),
        "right_total": sum(second),
        "left_only": diff[1],
        "right_only": diff[-1],
        "tie": diff[0],
    }


def summarize(pairs, rows, boards):
    reps = Counter(p["repetition"] for p in pairs)
    if reps != Counter(dict.fromkeys(range(1, 31), 5)):
        raise ValueError("Missing matched repetition")
    observed = {(r["job"], r["seed"]) for r in rows}
    expected = {(p["job"], s["seed"]) for p in pairs if p["changed"] for s in boards}
    if len(rows) != len(observed) or observed != expected:
        raise ValueError("Missing backup evaluation")
    subsets = {
        "all": rows,
        "missing": [r for r in rows if r["missing_target"]],
        "visible": [r for r in rows if not r["missing_target"]],
    }
    raw = []
    estimates = {}
    for left, right in CONTRASTS:
        ref = f"{left}_minus_{right}"
        estimates[ref] = {}
        for metric in rank_eval.OUTCOMES:
            diff = Counter()
            for r in rows:
                diff[r["job"]] += r[f"{left}_{metric}"] - r[f"{right}_{metric}"]
            blocks = [
                100 * mean(diff[p["job"]] for p in pairs if p["repetition"] == rep) / len(boards)
                for rep in sorted(reps)
            ]
            estimates[ref][metric] = rank_eval.estimate(blocks)
            for key, part in subsets.items():
                raw.append(
                    {
                        "contrast": ref,
                        "metric": metric,
                        "target": key,
                        **counts(part, left, right, metric),
                    }
                )
    return raw, estimates


def export(output, pairs, cases, usage):
    plan = logs.read(route_plan.PLAN)
    boards = list(contexts(ROOT, plan["boards"]))
    rows = compare(pairs, cases, boards)
    raw, estimates = summarize(pairs, rows, boards)
    output.mkdir(parents=True, exist_ok=False)
    diagnostics._json(
        output / "summary.json",
        {
            "usage": usage,
            "jobs": len(pairs),
            "warned": sum(r["warned"] for r in pairs),
            "backup": sum(r["changed"] for r in pairs),
            "boards": len(boards),
            "missing_target": sum(r["missing_target"] for r in boards),
            "shape_counts": dict(sorted(Counter(r["shape"] for r in boards).items())),
            "assigned_pairs": len(pairs) * len(boards),
            "estimates": estimates,
        },
    )
    diagnostics._csv(output / "boards.csv", boards)
    diagnostics._csv(
        output / "episodes.csv",
        [{**r, "events": json.dumps(r["events"], sort_keys=True)} for r in cases],
    )
    diagnostics._csv(output / "choices.csv", rows)
    diagnostics._csv(output / "counts.csv", raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "export"))
    parser.add_argument("--registered", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    audit = args.action == "export"
    if bool(args.output) != audit:
        parser.error("Use --output only with export")
    pairs, cases, usage = run(args.registered, audit=audit)
    if audit:
        export(args.output, pairs, cases, usage)
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
