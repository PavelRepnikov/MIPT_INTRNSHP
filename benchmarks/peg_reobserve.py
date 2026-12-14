"""An extra RGB-D measurement of the fixed opening after a successful pickup phase."""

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
RESULTS = DESIGN.parents[1] / "experiments" / "results"
JOB = f"{sim.PEG}/804/clearance"
SKIP = {*range(4, 16), *range(60, 64)}
SCENES = sorted(set(range(splits.DEVELOPMENT_END)) - SKIP)
MISSING = [20, 29, 31, 37, 66, 70, 75, 80, 81, 88, 92, 93, 95, 103, 111]
INSERT = """        if cycle == 0 and target is None and half is not None and mem.get('face') is not None:
            target = robot.peg_opening(obs, mem['face'], half)
            mem['target'] = target
"""


def controllers():
    """Only transport may change, and the original source comes from the earlier validation choice."""
    before = selection.from_tables(RESULTS / "peg-forward-runs.csv", JOB)
    definitions = program.definitions(before).decode()
    line = "        rel_R = mem.get('rel_R')\n        rel_t = mem.get('rel_t')\n"
    if definitions.count(line) != 1:
        raise ValueError("Expected one transport setup")
    after = program.validate(
        definitions.replace(line, INSERT + line), anchor=before, allowed="transport"
    ).source
    return {"original": before, "retry": after}


def prepare(spec):
    programs = controllers()
    if (
        spec["task"] != sim.PEG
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


def _initial(path):
    frame = path.read_bytes()
    if hashlib.sha256(frame[32:]).digest() != frame[:32]:
        raise ValueError("Corrupt reference frame")
    lm = robot.landmarks(protocol.decode(frame[96:], False), "peg")
    return lm is not None and lm["target"] is not None


def audit(root, result):
    """Use only the initial public frame to define strata, then compare the paired records."""
    summary = {"initial_target": [], "inspected_missing": [], "other_missing": []}
    pairs = []
    for scene in SCENES:
        available = _initial(root / "starts" / f"{scene}.bin")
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
        if available and not same:
            raise ValueError("Unexpected command change with an initial target")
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


def run(root, *, resume=False, keep_missing=False):
    spec = json.loads(DESIGN.read_text())
    result = fixed_panel.run(
        root,
        spec,
        prepare(spec),
        contrasts,
        implementation=__file__,
        resume=resume,
        keep_missing=keep_missing,
    )
    if "incomplete" in result:
        return result
    return {**result, **audit(root, result)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="new directory for the matched check")
    mode.add_argument("--export", type=Path, help="write the modified program without simulating")
    parser.add_argument("--resume", action="store_true")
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
            or args.export.suffix != ".py"
        ):
            parser.error("Use --export alone with a new Python file")
        code = prepare(json.loads(DESIGN.read_text()))["retry"]
        args.export.parent.mkdir(parents=True, exist_ok=True)
        with args.export.open("xb") as file:
            file.write(code)
        print(sandbox.identifier(code))
        return
    if args.summary and args.summary.exists():
        raise FileExistsError(args.summary)
    result = run(args.output, resume=args.resume, keep_missing=args.keep_missing)
    if args.reference and logs.read(args.reference) != result:
        parser.error("Matched results differ from the published comparison")
    if args.summary:
        logs.write(args.summary, result)
    print(json.dumps({k: v for k, v in result.items() if k not in ("cells", "pairs")}, indent=2))


if __name__ == "__main__":
    main()
