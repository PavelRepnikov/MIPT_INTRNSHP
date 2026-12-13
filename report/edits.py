"""Audit the interrupted panel and its continuation against a complete verification."""

import argparse
import copy
from pathlib import Path

from benchmarks import fixed_panel, peg_edits
from search import evaluation, logs

from .build import DATA


def outcome(path, policy, seed):
    data = logs.read(path)
    ep = data["episode"]
    if (
        data["policy"] != policy
        or ep["seed"] != seed
        or len(ep["state_hashes"]) != len(ep["actions"]) + 1
    ):
        raise ValueError(f"Bad episode identity or length at {path}")
    if data["success"] != (ep["outcome"] == "success"):
        raise ValueError(f"Inconsistent native outcome at {path}")
    trial = evaluation.summarize(data)
    return {
        "reset": trial["reset"],
        "actions": len(ep["actions"]),
        "commands": logs.digest(ep["actions"]),
        "states": logs.digest(ep["state_hashes"]),
        "outcome": ep["outcome"],
    }


def bounds(plan, cells, missing):
    key, scene = missing["program"], missing["scene"]
    if scene in cells[key]["solved"]:
        raise ValueError("Missing assignment already counted as solved")
    success = copy.deepcopy(cells)
    success[key]["solved"].append(scene)
    return {
        "as_failure": peg_edits.contrasts(plan, cells),
        "as_success": peg_edits.contrasts(plan, success),
    }


def audit(runs, verify=False):
    first = runs / "peg-edits"
    remaining = runs / "peg-edits-continuation"
    reference = runs / "peg-edits-verification"
    plan = logs.read(DATA / "peg-edits-plan.json")["plan"]
    incident = logs.read(DATA / "peg-edits-interruption.json")
    continuation = logs.read(remaining / "results.json")
    if (
        logs.digest(plan) != incident["design"]
        or fixed_panel._evidence(first) != incident["evidence"]
    ):
        raise ValueError("The original design or observations changed")
    if fixed_panel._evidence(remaining) != continuation["evidence"]:
        raise ValueError("Continuation observations changed")
    if verify:
        full = logs.read(reference / "results.json")
        if (
            full["results"] != logs.read(DATA / "peg-edits.json")
            or fixed_panel._evidence(reference) != full["evidence"]
        ):
            raise ValueError("The verification summary or its observations changed")

    cells, resets, repeated = {}, {}, {}
    actions = states = completed = 0
    missing = incident["missing"]
    for key in plan["order"]:
        policy = plan["menu"][key]["policy"]
        solved, observed = [], {}
        for seed in plan["development_scenes"]:
            rel = Path(key) / f"{seed}.json"
            files = [p / rel for p in (first, remaining) if (p / rel).exists()]
            if (key, seed) == (missing["program"], missing["scene"]):
                if files or completed != incident["completed"]:
                    raise ValueError("The interrupted assignment must remain unscored")
                continue
            if (
                len(files) != 1
                or files[0] != (first if completed < incident["completed"] else remaining) / rel
            ):
                raise ValueError(f"Unexpected assignment at {rel}")
            trial = outcome(files[0], policy, seed)
            if resets.setdefault(seed, trial["reset"]) != trial["reset"]:
                raise ValueError(f"Unequal starting states at {rel}")
            if repeated.setdefault((policy, seed), trial) != trial:
                raise ValueError(f"Repeated program diverged at {rel}")
            if verify and outcome(reference / rel, policy, seed) != trial:
                raise ValueError(f"The verification diverged at {rel}")
            if trial["outcome"] == "success":
                solved.append(seed)
            completed += 1
            actions += trial["actions"]
            states += trial["actions"] + 1
            observed[seed] = trial
        cells[key] = {"solved": solved, "observed": len(observed), "digest": logs.digest(observed)}
    if completed != plan["episode_cap"] - 1:
        raise ValueError("Expected exactly one missing outcome")
    return {
        "design": incident["design"],
        "charged": plan["episode_cap"],
        "completed": completed,
        "commands": actions,
        "states": states,
        "seconds_to_marker_plus_continuation": incident["last_marker_s"]
        + continuation["session_s"],
        "missing": missing,
        "cells": cells,
        "bounds": bounds(plan, cells, missing),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument(
        "--output", type=Path, help="Record the original outcomes before verification"
    )
    args = parser.parse_args()
    if args.output:
        if args.output.exists():
            raise FileExistsError(args.output)
        logs.write(args.output, audit(args.runs))
    else:
        results = audit(args.runs, verify=True)
        if results != logs.read(DATA / "peg-edits-observed.json"):
            raise ValueError("Observed summary changed")
        print(
            f"Matched {results['completed']} episodes, {results['commands']} actions and {results['states']} state hashes"
        )
