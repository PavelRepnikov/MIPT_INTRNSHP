"""Freeze a test of switching between two machine-generated programs on public sensor loss."""

import argparse
import random
from collections import Counter
from pathlib import Path

from benchmarks import splits
from evaluator import simulator as sim
from experiments import records
from search import logs, population
from study import design, register

from . import rank_eval, rank_plan

ID = "kit-routing-v1"
TASK = sim.PROCEDURAL
HERE = Path(__file__).resolve().parent
PLAN = HERE / "routing" / "plan.json"
WARNINGS = HERE / "results" / "frames" / "commands.json"
SEED = 2026121502
PILOTS = (0, 1, 2, 3, 4, 5, 8, 9, 17, 23, 42, 43)


def layouts():
    """Exclude entire boards, including all those assigned to the other supplementary study."""
    from evaluator.kits import KIT_COUNT, catalog

    exclude = set(PILOTS) | set(logs.read(rank_plan.PLAN)["panels"][TASK])
    for panel in design.main_plan()["panels"][TASK].values():
        exclude.update(panel)
    seen = {splits.kit_for_seed(s, KIT_COUNT) for s in exclude}
    boards = catalog()
    scenes = list(range(splits.DEVELOPMENT_END))
    random.Random(SEED).shuffle(scenes)
    panel = []
    for seed in scenes:
        board = splits.kit_for_seed(seed, KIT_COUNT)
        if board not in seen:
            panel.append(
                {"seed": seed, "board": board, "shape": int(boards[board]["obj_to_place"])}
            )
            seen.add(board)
    return panel


def warnings(commands):
    probes = {}
    for c in commands:
        if c["job"].split("/")[0] != TASK or c["frame"] not in (0, 5):
            continue
        tests = probes.setdefault(c["policy"], {})
        if c["frame"] in tests:
            raise ValueError("Repeated probe for the same source")
        tests[c["frame"]] = c["outcome"] != "valid"
    if not probes or any(set(p) != {0, 5} for p in probes.values()):
        raise ValueError("Missing pilot frame result")
    return {k: any(v.values()) for k, v in probes.items()}


def choose(job, rows, selected, flags):
    """The original winner stays available. A backup can only come from the same search."""
    original = {k: selected[k] for k in ("slot", "policy")}
    row = rows[original["slot"] - 1]
    if row["status"] != "evaluated" or row["policy"] != original["policy"]:
        raise ValueError("Wrong original selection")
    warned = flags[original["policy"]]
    eligible = [r for r in rows if r["status"] == "evaluated" and not flags[r["policy"]]]
    choice = population.archive(eligible, 1) if warned else []
    backup = {k: rows[choice[0] - 1][k] for k in ("slot", "policy")} if choice else original
    return {
        "job": job.key,
        "repetition": job.repetition,
        "warned": warned,
        "original": original,
        "alternative": backup,
        "changed": bool(choice),
    }


def derive(root=register.ROOT):
    selection = logs.read(register.SELECTION)
    register.check_selection(selection)
    probes = logs.read(WARNINGS)
    register.publication(WARNINGS)
    if selection["search"] != probes["search"] or selection["search"] != logs.read(
        root / "search" / "seal.json"
    ):
        raise ValueError("Different search")
    flags = warnings(probes["commands"])
    jobs = {j.key: j for j in design.jobs(design.main_plan()) if j.task == TASK}
    pairs = []
    for key, job in jobs.items():
        rows = [
            logs.read(logs.folder(root / "search" / key, i) / "decision.json")
            for i in range(1, job.slots + 1)
        ]
        pairs.append(choose(job, rows, selection["programs"][key], flags))
    panel = layouts()
    todo = rank_eval.schedule(pairs, jobs)
    if len(jobs) != 150 or not panel or len(todo) * len(panel) > 4608:
        raise ValueError("Study coverage or cost outside the planned budget")
    return {
        "study": ID,
        "plan_sha256": records.file_hash(PLAN.with_name("README.md")),
        "code_sha256": records.file_hash(Path(__file__)),
        "selection_sha256": logs.digest(selection),
        "warnings_sha256": logs.digest(probes),
        "seed": SEED,
        "max_episodes": 4608,
        "max_requests": 0,
        "boards": panel,
        "panels": {TASK: [i["seed"] for i in panel]},
        "pairs": pairs,
        "policies": len(todo),
        "episodes": len(todo) * len(panel),
    }


def frozen():
    if logs.read(PLAN) != derive():
        raise ValueError("Different routing intervention")
    for path in (PLAN, PLAN.with_name("README.md"), Path(__file__).resolve()):
        register.publication(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or (register.ROOT / "test" / "seal.json").exists():
            raise ValueError("Freeze the plan once before test completion")
        logs.write(PLAN, derive())
    else:
        frozen()
    data = logs.read(PLAN)
    print(
        "Boards",
        len(data["boards"]),
        "shapes",
        len(Counter(r["shape"] for r in data["boards"])),
        "warned",
        sum(p["warned"] for p in data["pairs"]),
        "backup",
        sum(p["changed"] for p in data["pairs"]),
        "sources",
        data["policies"],
        "episodes",
        data["episodes"],
    )


if __name__ == "__main__":
    main()
