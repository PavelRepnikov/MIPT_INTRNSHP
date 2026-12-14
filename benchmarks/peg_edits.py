"""Freeze the two parent diagnoses, then score all single numerical edits."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from statistics import mean

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import config, records
from search import logs, numeric, program

from . import fixed_panel, splits

DESIGN = Path(__file__).with_suffix(".json")
CONFIGS = Path(config.__file__).parent / "configs"


def design():
    spec = json.loads(DESIGN.read_text())
    scenes = spec["development_scenes"]
    if (
        spec["task"] != sim.PEG
        or set(spec["starts"]) != set(numeric.STARTS)
        or spec["phases"] != ["grasp", "place"]
        or spec["feedback_method"] != "phase"
        or spec["parameter_space"] != logs.digest(numeric.VALUES)
        or len(scenes) != len(set(scenes))
        or not scenes
        or any(type(s) is not int or not 0 <= s < splits.DEVELOPMENT_END for s in scenes)
        or spec["episode_cap"] != len(scenes) * 34
        or spec["model_calls"] != 0
    ):
        raise ValueError("Invalid single-edit design")
    for start in ("attachment", "insertion", "housing", *numeric.STARTS):
        panels = _registered(start)["tasks"][sim.PEG]
        if any(set(scenes).intersection(panels[p]) for p in ("search", "validation", "research")):
            raise ValueError(f"Overlap with peg-{start}")
    return spec


def _registered(start):
    return json.loads((CONFIGS / f"peg-{start}.json").read_text())


def _evidence(spec, start, root):
    """Only the untouched first program's public search measurements may affect a prediction."""
    manifest, result = records.results(root)
    expected = _registered(start)
    comparable = {
        k: v for k, v in manifest["spec"].items() if k not in ("mode", "replay", "transcripts")
    }
    if {**comparable, "mode": "local"} != expected or not result["replayable"]:
        raise ValueError(f"Expected a complete registered peg-{start} search")
    reference = None
    target = None
    for job in config.build(expected).jobs:
        path = root / "searches" / job.key / "checkpoint.json"
        parent = logs.read(path)["history"][0]
        if (
            parent["slot"] != 1
            or parent["status"] != "evaluated"
            or parent["policy"] != spec["starts"][start]
            or parent["parameters"] != numeric.STARTS[start]
        ):
            raise ValueError("Starting controller changed")
        trials = [
            {
                "seed": t["seed"],
                "reset": t["reset"],
                "actions": t["actions"],
                "feedback": {k: t["feedback"][k] for k in ("outcome", "diagnosis")},
            }
            for t in parent["trials"]
        ]
        if reference is not None and reference != trials:
            raise ValueError(f"Unmatched first-program trials in {job.key}")
        reference = trials
        if job.config.seed == spec["feedback_seed"] and job.method == spec["feedback_method"]:
            target = trials
    if not target:
        raise ValueError("Missing the prespecified parent measurements")
    return target


def _prepare(spec, evidence):
    """Rebuild the order, hashes and recommendations before opening the simulator."""
    menu, programs, predictions = {}, {}, {}
    for start, policy in spec["starts"].items():
        params = numeric.STARTS[start]
        source = program.validate(numeric.proposal(params)["source"]).source
        if sandbox.identifier(source) != policy:
            raise ValueError(f"Changed {start} source")
        root = f"{start}/parent"
        menu[root] = {"phase": None, "value": None, "policy": policy}
        programs[root] = source
        trials = evidence[start]
        if [t["seed"] for t in trials] != _registered(start)["tasks"][sim.PEG]["search"]:
            raise ValueError("Unexpected search layouts")
        choice = numeric.recommend(params, trials)
        choice["program"] = None
        for phase in spec["phases"]:
            for index, value in enumerate(numeric.VALUES[phase]):
                if value == params[phase]:
                    continue
                key = f"{start}/{phase}/{index}"
                child = numeric.proposal({**params, phase: value})["source"]
                raw = program.validate(child, anchor=source, allowed=phase).source
                menu[key] = {"phase": phase, "value": value, "policy": sandbox.identifier(raw)}
                programs[key] = raw
                if phase == choice["permission"] and value == choice["value"]:
                    choice["program"] = key
        predictions[start] = choice
    copies = Counter(sandbox.identifier(src) for src in programs.values())
    if Counter(copies.values()) != {1: 30, 2: 2}:
        raise ValueError("Expected 30 unique and two repeated programs")
    order = list(programs)
    random.Random(spec["order_seed"]).shuffle(order)
    frozen = {
        **spec,
        "evidence": logs.digest(evidence),
        "predictions": predictions,
        "menu": menu,
        "order": order,
    }
    return frozen, {k: programs[k] for k in order}


def freeze(roots, output):
    if output.exists():
        raise FileExistsError(output)
    spec = design()
    evidence = {k: _evidence(spec, k, roots[k]) for k in spec["starts"]}
    frozen, _ = _prepare(spec, evidence)
    logs.write(output, {"plan": frozen, "observations": evidence})
    return frozen["predictions"]


def contrasts(plan, cells):
    results = {}
    n = len(plan["development_scenes"])
    for start in plan["starts"]:
        parent = set(cells[f"{start}/parent"]["solved"])
        row = {"original": len(parent) / n}
        for phase in plan["phases"]:
            solved = [set(cells[k]["solved"]) for k in cells if k.startswith(f"{start}/{phase}/")]
            if len(solved) != 8:
                raise ValueError("Expected eight children in each branch")
            successes = sum(map(len, solved))
            row[phase] = {
                "successes": successes,
                "episodes": len(solved) * n,
                "rate": successes / (len(solved) * n),
                "recovered": sum(len(s - parent) for s in solved),
                "lost": sum(len(parent - s) for s in solved),
            }
        row["grasp_minus_place"] = row["grasp"]["rate"] - row["place"]["rate"]
        choice = plan["predictions"][start]
        selected = choice["program"]
        row["prespecified"] = None
        if selected is not None:
            rate = len(cells[selected]["solved"]) / n
            row["prespecified"] = {
                "program": selected,
                "rate": rate,
                "above_mean": rate - row[choice["permission"]]["rate"],
            }
        results[start] = row
    results["difference"] = (
        results["forward"]["grasp_minus_place"] - results["short"]["grasp_minus_place"]
    )
    # Integrate over the complete menu before selection. This is a one-edit
    # quantity, distinct from a rollout of the multi-step search.
    choices = plan["predictions"]
    results["one_edit"] = None
    if all(c["phase"] == "place" for c in choices.values()):
        grasp = mean(results[s]["grasp"]["rate"] for s in choices)
        place = mean(results[s]["place"]["rate"] for s in choices)
        results["one_edit"] = {
            "phase": place,
            "clearance": mean(results[s][c["permission"]]["rate"] for s, c in choices.items()),
            "random": (grasp + place) / 2,
            "always_grasp": grasp,
        }
    return results


def run(plan, output, *, resume=False, keep_missing=False, stop_after=None):
    locked = logs.read(plan)
    frozen, programs = _prepare(design(), locked["observations"])
    if frozen != locked["plan"]:
        raise ValueError("The frozen programs, feedback, order or predictions changed")
    return fixed_panel.run(
        output,
        frozen,
        programs,
        lambda cells: contrasts(frozen, cells),
        implementation=__file__,
        resume=resume,
        keep_missing=keep_missing,
        stop_after=stop_after,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("freeze", help="save public measurements and predictions")
    for name in numeric.STARTS:
        prepare.add_argument(f"--{name}", type=Path, required=True)
    execute = commands.add_parser("run", help="evaluate the frozen design")
    for item in (prepare, execute):
        item.add_argument("--output", type=Path, required=True)
    execute.add_argument("--plan", type=Path, required=True)
    execute.add_argument("--resume", action="store_true")
    execute.add_argument(
        "--stop-after", type=int, help="pause after this many total charged episodes"
    )
    execute.add_argument(
        "--keep-missing", action="store_true", help="skip and charge interrupted episodes on resume"
    )
    execute.add_argument("--summary", type=Path)
    execute.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        parents = {name: getattr(args, name) for name in numeric.STARTS}
        print(json.dumps(freeze(parents, args.output), indent=2))
        return
    if args.summary and args.summary.exists():
        raise FileExistsError(args.summary)
    result = run(
        args.plan,
        args.output,
        resume=args.resume,
        keep_missing=args.keep_missing,
        stop_after=args.stop_after,
    )
    if result.get("paused"):
        print(json.dumps(result))
        return
    if args.reference and logs.read(args.reference) != result:
        parser.error("The recorded behavior or scores changed")
    if args.summary:
        logs.write(args.summary, result)
    print(json.dumps(result.get("incomplete", result["contrasts"]), indent=2))


if __name__ == "__main__":
    main()
