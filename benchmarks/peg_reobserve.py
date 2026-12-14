"""Test one extra opening estimate at pickup or from the visible lip at reset."""

import argparse
import hashlib
import json
from pathlib import Path

from evaluator import protocol, robot, sandbox
from evaluator import simulator as sim
from experiments import selection
from search import evaluation, logs, program

from . import fixed_panel, splits

DESIGN = Path(__file__).with_suffix(".json")
SQUARE_DESIGN = DESIGN.with_name("peg_square.json")
RESULTS = DESIGN.parents[1] / "experiments" / "results"
JOB = f"{sim.PEG}/804/clearance"
SKIP = {*range(4, 16), *range(60, 64)}
SCENES = sorted(set(range(splits.DEVELOPMENT_END)) - SKIP)
MISSING = [20, 29, 31, 37, 66, 70, 75, 80, 81, 88, 92, 93, 95, 103, 111]
INSERT = """        if cycle == 0 and target is None and half is not None and mem.get('face') is not None:
            target = robot.peg_opening(obs, mem['face'], half)
            mem['target'] = target
"""
SQUARE = """            if cycle == 0 and mem['target'] is None and mem['face'] is not None:
                mem['target'] = robot.peg_opening(obs, mem['face'], mem['peg_half'], square=True)
"""


def controllers(*, square=False):
    """Only one phase may change. The original source comes from the earlier validation choice."""
    before = selection.from_tables(RESULTS / "peg-forward-runs.csv", JOB)
    definitions = program.definitions(before).decode()
    if square:
        line = "            mem['face'] = None if lm.get('face') is None else np.array(lm['face'], dtype=float)\n"
        replacement = line + SQUARE
        allowed = "perceive"
    else:
        line = "        rel_R = mem.get('rel_R')\n        rel_t = mem.get('rel_t')\n"
        replacement = INSERT + line
        allowed = "transport"
    if definitions.count(line) != 1:
        raise ValueError(f"Expected one {allowed} setup")
    after = program.validate(
        definitions.replace(line, replacement), anchor=before, allowed=allowed
    ).source
    return {"original": before, "retry": after}


def prepare(spec, *, square=False):
    programs = controllers(square=square)
    if (
        spec["id"] != ("peg-square" if square else "peg-reobserve")
        or spec["task"] != sim.PEG
        or spec["job"] != JOB
        or spec["programs"] != {k: sandbox.identifier(v) for k, v in programs.items()}
        or spec["development_scenes"] != SCENES
        or spec["inspected_missing"] != MISSING
        or spec["episode_cap"] != 2 * len(SCENES)
        or spec["model_calls"] != 0
    ):
        raise ValueError("The fixed opening comparison changed")
    return programs


def contrasts(cells):
    a, b = (set(cells[k]["solved"]) for k in ("original", "retry"))
    return {
        "wins": sorted(b - a),
        "losses": sorted(a - b),
        "both": len(a & b),
        "neither": len(SCENES) - len(a | b),
        "difference": (len(b) - len(a)) / len(SCENES),
    }


def _initial(path, *, square=False):
    frame = path.read_bytes()
    if hashlib.sha256(frame[32:]).digest() != frame[:32]:
        raise ValueError("Corrupt reference frame")
    obs = protocol.decode(frame[96:], False)
    lm = robot.landmarks(obs, "peg")
    available = lm is not None and lm["target"] is not None
    inferred = None
    if square and not available:
        inferred = (
            lm is not None
            and robot.peg_opening(obs, lm["face"], lm["half"], square=True) is not None
        )
    return available, inferred


def audit(root, result, *, square=False):
    """Use only the initial public frame to define strata, then compare the paired records."""
    summary = {"initial_target": [], "inspected_missing": [], "other_missing": []}
    pairs = []
    for scene in SCENES:
        available, inferred = _initial(root / "starts" / f"{scene}.bin", square=square)
        if available and scene in MISSING:
            raise ValueError("An inspected missing target changed")
        group = (
            "initial_target"
            if available
            else ("inspected_missing" if scene in MISSING else "other_missing")
        )
        records = [logs.read(root / name / f"{scene}.json") for name in ("original", "retry")]
        trials = [evaluation.summarize(r) for r in records]
        episodes = [r["episode"] for r in records]
        if trials[0]["reset"] != trials[1]["reset"]:
            raise ValueError("Unmatched physical reset")
        if any(
            r["policy"] != result["cells"][name]["policy"]
            for r, name in zip(records, ("original", "retry"), strict=True)
        ):
            raise ValueError("Unexpected policy")
        steps = [len(e["actions"]) for e in episodes]
        if any(
            e["task"] != sim.PEG
            or e["seed"] != scene
            or len(e["state_hashes"]) != len(e["actions"]) + 1
            for e in episodes
        ):
            raise ValueError("Unexpected episode or physical state count")
        same = trials[0]["actions"] == trials[1]["actions"]
        if same and episodes[0]["state_hashes"] != episodes[1]["state_hashes"]:
            raise ValueError("Physical histories diverged on identical commands")
        if (available or inferred is False) and not same:
            raise ValueError("Unexpected command change without a new target")
        first = next(
            (
                i
                for i, (a, b) in enumerate(
                    zip(episodes[0]["actions"], episodes[1]["actions"], strict=False)
                )
                if a != b
            ),
            None,
        )
        if not same and first is None:
            first = min(steps)
        row = {
            "scene": scene,
            "group": group,
            **({"inferred": inferred} if square else {}),
            "original": records[0]["success"],
            "retry": records[1]["success"],
            "first_changed_tick": first,
            "steps": steps,
            "reset": trials[0]["reset"],
            "actions": [t["actions"] for t in trials],
            "states": [logs.digest(e["state_hashes"]) for e in episodes],
        }
        pairs.append(row)
        summary[group].append(row)
    for name in ("original", "retry"):
        if [r["scene"] for r in pairs if r[name]] != result["cells"][name]["solved"]:
            raise ValueError("Native scores differ from panel")
    return {
        "groups": {
            key: {
                "layouts": len(items),
                "original": sum(r["original"] for r in items),
                "retry": sum(r["retry"] for r in items),
                "changed": sum(r["first_changed_tick"] is not None for r in items),
            }
            for key, items in summary.items()
        },
        "pairs": pairs,
    }


def run(root, *, resume=False, keep_missing=False, square=False, stop_after=None):
    spec = json.loads((SQUARE_DESIGN if square else DESIGN).read_text())
    result = fixed_panel.run(
        root,
        spec,
        prepare(spec, square=square),
        contrasts,
        implementation=__file__,
        resume=resume,
        keep_missing=keep_missing,
        stop_after=stop_after,
    )
    if "incomplete" in result or result.get("paused"):
        return result
    return {**result, **audit(root, result, square=square)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="new directory for the matched check")
    mode.add_argument("--export", type=Path, help="write the modified program without simulating")
    parser.add_argument(
        "--square",
        action="store_true",
        help="fit the visible lower edge at reset instead of waiting for pickup",
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--stop-after", type=int, help="pause after this many total charged episodes"
    )
    parser.add_argument("--keep-missing", action="store_true")
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if args.export:
        if (
            args.resume
            or args.keep_missing
            or args.summary
            or args.reference
            or args.stop_after is not None
            or args.export.suffix != ".py"
        ):
            parser.error("Use --export alone with a new Python file")
        design = SQUARE_DESIGN if args.square else DESIGN
        code = prepare(json.loads(design.read_text()), square=args.square)["retry"]
        args.export.parent.mkdir(parents=True, exist_ok=True)
        with args.export.open("xb") as file:
            file.write(code)
        print(sandbox.identifier(code))
        return
    if args.summary and args.summary.exists():
        raise FileExistsError(args.summary)
    result = run(
        args.output,
        resume=args.resume,
        keep_missing=args.keep_missing,
        square=args.square,
        stop_after=args.stop_after,
    )
    if result.get("paused"):
        print(json.dumps(result))
        return
    if args.reference and logs.read(args.reference) != result:
        parser.error("Matched results differ from the published comparison")
    if args.summary:
        logs.write(args.summary, result)
    print(json.dumps({k: v for k, v in result.items() if k not in ("cells", "pairs")}, indent=2))


if __name__ == "__main__":
    main()
