"""Prospective follow-up on frozen autonomous programs using development layouts.

Choice depends solely on the search journal. Simulator truth beyond native
success, the validation panels and the test panels are not read here.
"""

import argparse
import random
from pathlib import Path

from benchmarks import splits
from collection import amendment
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, population
from study import design, register, workflow

HERE = Path(__file__).resolve().parent
PLAN = HERE / "ranking" / "plan.json"
CHOICES = HERE / "ranking" / "choices.json"
METHODS = ("phase", "fresh")
SEED = 2026121412
STAGES = (
    "wins",
    "second_operation",
    "stable_arrival",
    "arrival",
    "transport",
    "valid",
    "progress",
    "negative_slot",
)


def schedule():
    from evaluator.kits import KIT_COUNT, SHAPES, catalog

    rng = random.Random(SEED)
    panels = {}
    for task in design.TASKS:
        order = list(range(splits.DEVELOPMENT_END))
        rng.shuffle(order)
        if task == sim.PROCEDURAL:
            first = {}
            boards = catalog()
            for s in order:
                shape = boards[splits.kit_for_seed(s, KIT_COUNT)]["obj_to_place"]
                first.setdefault(shape, s)
            panels[task] = [first[k] for k in range(len(SHAPES))]
        else:
            panels[task] = order[:20]
    return panels


def plan():
    return {
        "study": "leader-check-v1",
        "scope": "supplementary development evaluation",
        "seed": SEED,
        "methods": list(METHODS),
        "panels": schedule(),
        "max_episodes": 5200,
        "max_requests": 0,
        "order": list(STAGES),
        "source_sha256": records.file_hash(Path(__file__)),
        "protocol_sha256": records.file_hash(PLAN.with_name("README.md")),
        "primary_registration": logs.digest(logs.read(register.LOCK)),
    }


def score(row):
    """Only public feedback from complete proposals can break a native tie."""
    if row["status"] != "evaluated":
        raise ValueError("A partial or invalid proposal has no rank")
    second = stable = arrival = transport = valid = 0
    for trial in row["trials"]:
        feedback = trial["feedback"]
        if feedback["outcome"] in evaluation.ERRORS:
            continue
        valid += 1
        report = feedback["diagnosis"]
        prior = report.get("previous", {})
        reached = set(report["reached"]) | set(prior.get("reached", []))
        second += int(bool(prior))
        stable += int("place" in report["reached"] and bool(report.get("stable")))
        arrival += int("place" in reached)
        transport += int("transport" in reached)
    return (
        row["successes"],
        second,
        stable,
        arrival,
        transport,
        valid,
        row["progress"],
        -row["slot"],
    )


def choices(job, rows, expected):
    candidates = [r for r in rows if r["status"] == "evaluated"]
    baseline = population.archive(rows, 1, rank_arrivals=job.rank_arrivals)
    first = rows[baseline[0] - 1] if baseline else None
    other = max(candidates, key=score, default=None)

    def identify(row):
        return (
            {"slot": row["slot"], "policy": row["policy"]}
            if row
            else {"slot": None, "policy": None}
        )

    if not all(expected[k] == v for k, v in identify(first).items()):
        raise ValueError("Registered search leader failed reconstruction")
    changed = identify(first)["policy"] != identify(other)["policy"]
    if changed and first["successes"] != other["successes"]:
        raise ValueError("Alternative sacrificed a native win")
    return {
        "job": job.key,
        "repetition": job.repetition,
        "original": identify(first),
        "alternative": identify(other),
        "changed": changed,
        "vectors": {str(row["slot"]): list(score(row)) for row in candidates},
    }


def derive(root, data):
    if data["manifest"]["identity"]["id"] != design.ID or set(data["stages"]) != {"search"}:
        raise ValueError("Rank only the sealed search stage")
    manifest = data["manifest"]["identity"]["plan"]
    items = []
    for job in design.jobs(manifest):
        if job.condition not in METHODS:
            continue
        rows = [
            logs.read(logs.folder(root / "search" / job.key, i) / "decision.json")
            for i in range(1, job.slots + 1)
        ]
        items.append(choices(job, rows, data["search"][job.key]["curve"][-1]))
    if len(items) != 130 or len({r["job"] for r in items}) != 130:
        raise ValueError("Incomplete set of autonomous archives")
    return {"plan": logs.digest(plan()), "seal": data["stages"]["search"]["seal"], "pairs": items}


def frozen():
    if logs.read(PLAN) != plan():
        raise ValueError("The supplementary ranking plan changed")
    for path in (PLAN, PLAN.with_name("README.md"), Path(__file__).resolve()):
        register.publication(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "freeze", "verify"))
    args = parser.parse_args()
    if args.action == "plan":
        if PLAN.exists():
            raise FileExistsError(PLAN)
        logs.write(PLAN, plan())
        return
    frozen()
    with amendment.applied():
        result = derive(register.ROOT, workflow.run("search", audit=True))
    if args.action == "freeze":
        if (
            CHOICES.exists()
            or (register.ROOT / "validation").exists()
            or register.SELECTION.exists()
        ):
            raise ValueError("Freeze once after sealed search and before validation")
        logs.write(CHOICES, result)
    else:
        if result != logs.read(CHOICES):
            raise ValueError("Frozen supplementary candidates changed")
        register.publication(CHOICES)
    print(
        "Paired jobs",
        len(result["pairs"]),
        "different leaders",
        sum(r["changed"] for r in result["pairs"]),
    )


if __name__ == "__main__":
    main()
