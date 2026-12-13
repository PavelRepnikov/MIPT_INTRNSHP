"""Evaluate the four previously frozen grip and refit variants without selecting a winner."""

import argparse
import json
import time
from pathlib import Path
from types import SimpleNamespace

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import config, records
from search import evaluation, logs, program, variation
from search.resets import MatchedStarts

from . import splits

DESIGN = Path(__file__).with_suffix(".json")


def prepare(spec):
    """Check all four source hashes, phase differences, scene identities and costs before launch."""
    seeds = spec["development_scenes"]
    if (
        spec["task"] != sim.PEG
        or spec["methods"] != ["fixed", "housing"]
        or spec["slots"] != [1, 5]
        or spec["from"] != "peg-housing"
        or spec["search_seed"] != 202601
    ):
        raise ValueError("Expected the two frozen grips and two refit choices")
    if (
        len(seeds) != len(set(seeds))
        or not seeds
        or any(type(s) is not int or not 0 <= s < splits.DEVELOPMENT_END for s in seeds)
    ):
        raise ValueError("Use distinct development scenes")
    if len(seeds) * 4 != spec["episode_cap"] or spec["model_calls"] != 0:
        raise ValueError("Expected four evaluations per scene and no model calls")
    for previous in ("peg-attachment", "peg-insertion", "peg-housing"):
        task = json.loads(
            (Path(config.__file__).parent / "configs" / f"{previous}.json").read_text()
        )["tasks"][sim.PEG]
        if any(set(seeds).intersection(task[p]) for p in ("search", "validation", "research")):
            raise ValueError(f"Overlap with {previous}")
    programs = {}
    for method in spec["methods"]:
        for slot in spec["slots"]:
            _, generated = variation.proposal(method, slot)
            source = generated["source"]
            raw = program.validate(source).source
            if sandbox.identifier(raw) != spec["programs"][method][str(slot)]:
                raise ValueError("The chosen source changed")
            if method == "housing":
                program.validate(source, anchor=programs["fixed", slot], allowed="grasp")
            if slot == 5:
                program.validate(source, anchor=programs[method, 1], allowed="transport")
            programs[method, slot] = raw
    return programs


def contrasts(cells):
    def pair(after, before):
        a, b = [set(cells[k]["solved"]) for k in (after, before)]
        return {
            "wins": len(a - b),
            "losses": len(b - a),
            "both": len(a & b),
            "neither": cells[after]["episodes"] - len(a | b),
            "difference": (len(a) - len(b)) / cells[after]["episodes"],
        }

    with_refit = pair("housing/5", "fixed/5")
    without = pair("housing/1", "fixed/1")
    return {
        "grip_with_refit": with_refit,
        "grip_without_refit": without,
        "refit_fixed": pair("fixed/5", "fixed/1"),
        "refit_housing": pair("housing/5", "housing/1"),
        "interaction": with_refit["difference"] - without["difference"],
    }


def _collect(root, spec, programs):
    cfg = SimpleNamespace(scenes=spec["development_scenes"], condition=None)
    cells = {}
    env = MatchedStarts(sim.make_env(sim.PEG, False), root)
    try:
        for (method, slot), source in programs.items():
            key = f"{method}/{slot}"
            path = root / key
            path.mkdir(parents=True, exist_ok=True)
            row = {
                "policy": sandbox.identifier(source),
                "trials": [],
                "simulator_calls": 0,
                "successes": 0,
            }
            evaluation.run_trials(path, env, cfg, source, [], row)
            if row["status"] == "interrupted":
                raise ValueError(
                    f"Interrupted attempt in {key}. An automatic retry would exceed the design."
                )
            solved = [t["seed"] for t in row["trials"] if t["feedback"]["outcome"] == "success"]
            cells[key] = {
                "policy": row["policy"],
                "episodes": row["simulator_calls"],
                "solved": solved,
                "actions": sum(t["feedback"]["steps"] for t in row["trials"]),
                "behavior": row["behavior"],
            }
            print(f"{key} solved {len(solved)}/{row['simulator_calls']}", flush=True)
    finally:
        env.close()
    if sum(c["episodes"] for c in cells.values()) != spec["episode_cap"]:
        raise ValueError("Incomplete factorial evaluation")
    return {"design": logs.digest(spec), "cells": cells, "contrasts": contrasts(cells)}


def run(root, *, resume=False):
    spec = json.loads(DESIGN.read_text())
    programs = prepare(spec)
    identity = {"design": spec, "code": records.code(), "audit": records.file_hash(Path(__file__))}
    if not resume:
        root.mkdir(exist_ok=False, parents=True)
        logs.write(root / "design.json", identity)
    with logs.locked(root):
        if logs.read(root / "design.json") != identity:
            raise ValueError("The ablation design or code changed")
        start = time.perf_counter()
        result = _collect(root, spec, programs)
        path = root / "results.json"
        if path.exists():
            if logs.read(path)["results"] != result:
                raise ValueError("Saved trials changed")
        else:
            logs.write(path, {"results": result, "session_s": time.perf_counter() - start})
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--summary", type=Path, help="write a local, timing-independent summary")
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    result = run(args.output, resume=args.resume)
    if args.reference and logs.read(args.reference) != result:
        parser.error("The recorded contrasts or behavior hashes changed")
    if args.summary:
        if args.summary.exists():
            raise FileExistsError(args.summary)
        logs.write(args.summary, result)
    print(json.dumps(result["contrasts"], indent=2))


if __name__ == "__main__":
    main()
