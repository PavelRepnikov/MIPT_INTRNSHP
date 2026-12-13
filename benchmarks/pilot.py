"""Run matched random and initial policies. Replay all actions in fresh processes."""

import argparse
import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from evaluator import recording, sandbox, simulator

from .audit import TASKS

SEEDS = (0, 1, 2, 3, 17, 23, 42, 43)
RANDOM = Path(__file__).resolve().parents[1] / "examples/random_control.py"


def _evaluator(*args):
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    subprocess.run([sys.executable, "-m", "evaluator", *args], env=env, check=True)


def run_task(root, task, proposal):
    folder = root / task
    folder.mkdir()
    # Keep model output as data in the repository. Only the worker compiles it.
    source = proposal["source"].encode()
    if sandbox.identifier(source) != proposal["generation"]["policy"]:
        raise ValueError(f"Proposal digest mismatch for {task}")
    candidate = folder / "initial.py"
    candidate.write_bytes(source)
    policies = {"random": RANDOM, "initial": candidate}
    for name, path in policies.items():
        dest = folder / name
        _evaluator(
            "run",
            "--tasks",
            task,
            "--seeds",
            *map(str, SEEDS),
            "--candidate",
            path,
            "--output",
            dest,
        )
        _evaluator("replay", dest)
    return compare(folder, task, policies)


def compare(folder, task, policies):
    """Stop if the two policies did not receive exactly the same initial scenes."""
    resets = None
    results = {}
    for name, path in policies.items():
        dest = folder / name
        run = json.loads((dest / "summary.json").read_text())
        label = sandbox.identifier(sandbox.load_source(path))
        if (
            run["policy"] != label
            or run["seeds"] != list(SEEDS)
            or list(run["tasks"]) != [task]
            or run["worker_limits"] != sandbox.LIMITS
        ):
            raise ValueError(f"Unexpected pilot manifest in {dest}")
        records = [
            recording.read(dest / task / f"{seed}.json", expected_policy=label) for seed in SEEDS
        ]
        scenes = []
        episodes = []
        for seed, (ep, settings) in zip(SEEDS, records, strict=True):
            if (ep.task, ep.seed, ep.limit) != (task, seed, simulator.HORIZONS[task]):
                raise ValueError(f"Unexpected episode in {dest}")
            if not ep.reset_sensor_hash:
                raise ValueError(f"Missing initial sensor digest in {dest}")
            scenes.append((ep.layout_hash, ep.state_hashes[0], ep.reset_sensor_hash, settings))
            episodes.append(
                {
                    "seed": seed,
                    "outcome": ep.outcome,
                    "error_type": ep.error_type,
                    "steps": len(ep.actions),
                    "milestones": ep.milestones,
                    "elapsed_s": ep.elapsed_s,
                    "policy_s": ep.policy_s,
                    "actions_sha256": hashlib.sha256(
                        np.asarray(ep.actions, dtype="<f4").tobytes()
                    ).hexdigest(),
                    "final_state": ep.state_hashes[-1],
                }
            )
        if len({scene[0] for scene in scenes}) != len(SEEDS):
            raise ValueError(f"Repeated layout in {dest}")
        if resets is not None and scenes != resets:
            raise ValueError(f"Unmatched initial conditions for {task}")
        resets = scenes
        results[name] = {
            "policy": label,
            "summary": run["tasks"][task],
            "run_s": run["elapsed_s"],
            "episodes": episodes,
        }
    return {
        "simulator": resets[0][3],
        "worker_limits": sandbox.LIMITS,
        "resets": [
            {"seed": seed, "layout": layout, "state": state, "sensors": sensors}
            for seed, (layout, state, sensors, _) in zip(SEEDS, resets, strict=True)
        ],
        "policies": results,
    }


def verify_reference(report, reference):
    """Compare every recorded field except the three wall-clock measurements."""

    def stable(result):
        result = copy.deepcopy(result)
        for policy in result["policies"].values():
            del policy["run_s"]
            for episode in policy["episodes"]:
                del episode["elapsed_s"], episode["policy_s"]
        return result

    if report.keys() != reference.keys():
        raise ValueError("The tasks differ from the reference pilot")
    for task, result in report.items():
        if stable(result) != stable(reference[task]):
            raise ValueError(f"{task} differs from the reference pilot outside timing fields")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposals", type=Path, default=Path("benchmarks/initial"))
    parser.add_argument("--reference", type=Path, help="compare against a prior pilot.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text()) if args.reference else None
    args.output.mkdir(parents=True, exist_ok=False)
    report = {}
    for task in TASKS:
        proposal = json.loads((args.proposals / f"{task}.json").read_text())
        report[task] = run_task(args.output, task, proposal)
    recording.write_json(args.output / "pilot.json", report)
    print(f"Matched resets and replay verified for {len(TASKS) * len(SEEDS) * 2} episodes.")
    if args.reference:
        verify_reference(report, reference)
        print("All recorded fields match the reference pilot except timings, which are excluded.")


if __name__ == "__main__":
    main()
