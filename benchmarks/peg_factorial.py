"""Evaluate the four previously frozen grip and refit variants without selecting a winner."""

import argparse
import json
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import config
from search import logs, program, variation

from . import fixed_panel, splits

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


def run(root, *, resume=False, keep_missing=False, stop_after=None):
    spec = json.loads(DESIGN.read_text())
    programs = {f"{method}/{slot}": raw for (method, slot), raw in prepare(spec).items()}
    return fixed_panel.run(
        root,
        spec,
        programs,
        contrasts,
        implementation=__file__,
        resume=resume,
        keep_missing=keep_missing,
        stop_after=stop_after,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--stop-after", type=int, help="pause after this many total charged episodes"
    )
    parser.add_argument(
        "--keep-missing", action="store_true", help="skip and charge interrupted episodes on resume"
    )
    parser.add_argument("--summary", type=Path, help="write a local, timing-independent summary")
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    result = run(
        args.output, resume=args.resume, keep_missing=args.keep_missing, stop_after=args.stop_after
    )
    if result.get("paused"):
        print(json.dumps(result))
        return
    if args.reference and logs.read(args.reference) != result:
        parser.error("The recorded contrasts or behavior hashes changed")
    if args.summary:
        if args.summary.exists():
            raise FileExistsError(args.summary)
        logs.write(args.summary, result)
    print(json.dumps(result.get("incomplete", result["contrasts"]), indent=2))


if __name__ == "__main__":
    main()
