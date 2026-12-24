"""Fix all ToolHang sources and a new development panel before collecting any cues."""

import argparse
import random
from pathlib import Path

from benchmarks import splits
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, population
from study import design, register, workflow

from .check_main import require

ID = "frame-cues-v1"
ROOT = design.PROJECT / "runs" / ID
HERE = Path(__file__).resolve().parent
PLAN = HERE / "cues" / "plan.json"
SEARCH = PLAN.parent / "search"
CHOICES = SEARCH / "choices.json"
MATERIALS = [
    PLAN.with_name("README.md"),
    *[HERE / f"{m}.py" for m in ("frame_cues", "cue_plan", "cue_replay", "cue_eval")],
]
SEED = 2026121506


def layouts():
    reserved = {
        i for task in design.main_plan()["panels"].values() for p in task.values() for i in p
    }
    rng = random.Random(SEED)
    values = []
    while len(values) < 20:
        seed = rng.randrange(splits.DEVELOPMENT_END, 2**31)
        if seed not in reserved:
            values.append(seed)
            reserved.add(seed)
    return values


def archive(job, root):
    rows = [
        logs.read(logs.folder(root / "search" / job.key, slot) / "decision.json")
        for slot in range(1, job.slots + 1)
    ]
    require([r["slot"] for r in rows] == list(range(1, 11)), "all proposal slots")
    leaders = population.archive(rows, 1)
    require(len(leaders) == 1 and not job.rank_arrivals, "ToolHang leader")
    candidates = []
    for row in rows:
        if row["status"] != "evaluated":
            continue
        slot, policy = row["slot"], row["policy"]
        source = sandbox.load_source(workflow.program_path(root, job.key, slot))
        require(sandbox.identifier(source) == policy, "candidate source")
        require([t["seed"] for t in row["trials"]] == list(job.scenes), "search panel order")
        candidates.append({k: row[k] for k in ("slot", "policy", "successes", "progress")})
    return {
        "job": job.key,
        "method": job.condition,
        "repetition": job.repetition,
        "original": leaders[0],
        "candidates": candidates,
    }


def derive(root=register.ROOT):
    groups = [
        archive(job, root) for job in design.jobs(design.main_plan()) if job.task == sim.TOOLHANG
    ]
    distinct = {}
    for group in groups:
        for row in group["candidates"]:
            distinct.setdefault(
                row["policy"],
                {
                    "task": sim.TOOLHANG,
                    "job": group["job"],
                    "slot": row["slot"],
                    "policy": row["policy"],
                },
            )
    schedule = list(distinct.values())
    random.Random(SEED + 1).shuffle(schedule)
    require(len(groups) == 25 and sum(len(g["candidates"]) for g in groups) == 150, "archives")
    require(len(schedule) == 89, "unique evaluated ToolHang programs")
    scenes = layouts()
    return {
        "study": ID,
        "scope": "exploratory ToolHang development comparison",
        "materials": {p.name: records.file_hash(p) for p in MATERIALS},
        "seals": {stage: logs.read(root / stage / "seal.json") for stage in workflow.STAGES},
        "seed": SEED,
        "panels": {sim.TOOLHANG: scenes},
        "groups": groups,
        "schedule": schedule,
        "episodes": len(schedule) * len(scenes),
        "max_requests": 0,
    }


def frozen():
    plan = logs.read(PLAN)
    require(plan == derive(), "fixed frame-cue comparison")
    for path in [*MATERIALS, PLAN]:
        register.publication(path)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or ROOT.exists() or SEARCH.exists():
            raise ValueError("Publish once, before the observation and layout checks")
        plan = derive()
        logs.write(PLAN, plan)
    else:
        plan = frozen()
    print(len(plan["groups"]), "jobs,", len(plan["schedule"]), "sources,", plan["episodes"], "runs")


if __name__ == "__main__":
    main()
