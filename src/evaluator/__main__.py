"""Evaluate ManiSkill and robosuite policies and replay recorded actions."""

import argparse
import json
import math
import time
from collections import Counter
from pathlib import Path

from . import recording, sandbox
from . import simulator as sim
from .diagnostic import RGBDCheck
from .policy import Smoke, hold
from .prompts import policy_prompt
from .rollout import Episode, run_episode


def summarize(results: list[Episode]) -> dict:
    successes = sum(ep.success for ep in results)
    summary = {
        "episodes": len(results),
        "successes": successes,
        "success_rate": successes / len(results),
        "outcomes": dict(Counter(ep.outcome for ep in results)),
        "steps": sum(len(ep.actions) for ep in results),
        "distinct_layouts": len({ep.layout_hash for ep in results}),
    }
    if results[0].task not in sim.WARMUPS:
        summary["milestones"] = dict(Counter(key for ep in results for key in ep.milestones))
    return summary


def trusted_policy(name: str, task: str):
    if name == "rgbd-check":
        return RGBDCheck(pyramid=task == "StackPyramid-v1")
    if name == "smoke":
        return Smoke()
    if name == "hold":
        return hold
    raise ValueError("Unknown built-in policy")


def evaluate(args):
    if args.video and args.physics_only:
        raise ValueError("--video requires RGB-D rendering")
    if args.policy == "rgbd-check" and args.physics_only:
        raise ValueError("rgbd-check requires RGB-D rendering")
    if args.policy == "rgbd-check" and set(args.tasks).difference(sim.WARMUPS):
        raise ValueError("rgbd-check only supports the stacking warm-ups")
    if len(set(args.tasks)) != len(args.tasks) or len(set(args.seeds)) != len(args.seeds):
        raise ValueError("Use unique tasks and seeds within a run")
    if not all(0 <= seed < 2**32 for seed in args.seeds):
        raise ValueError("Seeds must be unsigned 32-bit integers")
    if args.max_steps is not None and not 1 <= args.max_steps <= min(
        sim.HORIZONS[task] for task in args.tasks
    ):
        raise ValueError("Choose a positive --max-steps within every selected task horizon")
    if not math.isfinite(args.policy_timeout) or args.policy_timeout <= 0:
        raise ValueError("The policy timeout must be finite and positive")

    source = sandbox.load_source(args.candidate) if args.candidate is not None else None
    label = sandbox.identifier(source) if source is not None else args.policy
    started = time.perf_counter()
    args.output.mkdir(parents=True, exist_ok=False)
    summary = {"policy": label, "seeds": args.seeds, "tasks": {}}
    if source is not None:
        summary["worker_limits"] = sandbox.LIMITS
    for task in args.tasks:
        folder = args.output / task
        folder.mkdir()
        results = []
        env = sim.make_env(task, args.physics_only)
        try:
            metadata = sim.metadata(env, args.physics_only)
            for seed in args.seeds:
                path = folder / f"{seed}.json"
                with recording.video(
                    env, path.with_suffix(".mp4") if args.video else None
                ) as capture:
                    options = {
                        "seed": seed,
                        "max_steps": args.max_steps,
                        "physics_only": args.physics_only,
                        "policy_timeout_s": args.policy_timeout,
                        "on_frame": capture,
                    }
                    if source is not None:
                        episode = sandbox.run_candidate(env, source, **options)
                    else:
                        episode = run_episode(env, trusted_policy(args.policy, task), **options)
                recording.save(path, episode, metadata, label, args.policy_timeout)
                results.append(episode)
                print(
                    f"{task} seed={seed} {episode.outcome} steps={len(episode.actions)} "
                    f"elapsed={episode.elapsed_s:.2f}s",
                    flush=True,
                )
        finally:
            env.close()

        summary["tasks"][task] = summarize(results)

    summary["elapsed_s"] = time.perf_counter() - started
    recording.write_json(args.output / "summary.json", summary)
    print(f"Saved {args.output / 'summary.json'}")


def verify_task(records, video_path=None):
    task = records[0][0].task
    physics_only = records[0][1]["settings"]["render_backend"] == "none"
    env = sim.make_env(task, physics_only)
    try:
        for episode, metadata in records:
            recording.replay(env, episode, metadata, video_path)
            print(
                f"Verified {task} seed={episode.seed} reset + {len(episode.actions)} steps "
                f"(recorded {episode.outcome})",
                flush=True,
            )
    finally:
        env.close()


def verify(args):
    if not args.episode.is_dir():
        verify_task([recording.read(args.episode)], args.video)
        return
    if args.video:
        raise ValueError("To record a replay video, select one episode JSON file")

    summary = json.loads((args.episode / "summary.json").read_text())
    if not summary["tasks"] or not summary["seeds"]:
        raise ValueError("Empty evaluation run")
    if len(set(summary["seeds"])) != len(summary["seeds"]):
        raise ValueError("Duplicate seeds in evaluation summary")
    for task, expected in summary["tasks"].items():
        if task not in sim.HORIZONS:
            raise ValueError(f"Unknown task {task}")
        records = []
        for seed in summary["seeds"]:
            path = args.episode / task / f"{int(seed)}.json"
            ep, meta = recording.read(path, expected_policy=summary["policy"])
            if (ep.task, ep.seed) != (task, seed):
                raise ValueError(f"Task or seed mismatch in {path}")
            records.append((ep, meta))
        if summarize([ep for ep, _ in records]) != expected:
            raise ValueError(f"Summary does not match the recorded episodes for {task}")
        verify_task(records)


def main():
    parser = argparse.ArgumentParser(prog="python -m evaluator", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="evaluate one or more tasks")
    run.add_argument(
        "--tasks",
        choices=sim.HORIZONS,
        nargs="+",
        default=list(sim.WARMUPS),
        help="tasks to evaluate (default: both warm-ups)",
    )
    run.add_argument(
        "--seeds", type=int, nargs="+", default=[0, 1], help="reset seeds (default: 0 1)"
    )
    policies = run.add_mutually_exclusive_group()
    policies.add_argument(
        "--policy",
        choices=("smoke", "hold", "rgbd-check"),
        default="smoke",
        help="use rgbd-check to attempt stacking (default: smoke)",
    )
    policies.add_argument(
        "--candidate", type=Path, help="execute a Python act(obs) file in a fresh isolated worker"
    )
    run.add_argument("--max-steps", type=int, help="shorten the native task horizon")
    run.add_argument("--policy-timeout", type=float, default=5.0, help="seconds per action")
    run.add_argument("--output", type=Path, required=True, help="new directory for this run")
    run.add_argument("--physics-only", action="store_true", help="disable cameras and rendering")
    run.add_argument("--video", action="store_true", help="save a three-view MP4 per episode")
    run.set_defaults(func=evaluate)
    prompt = commands.add_parser("prompt", help="print the public RGB-D policy instructions")
    prompt.add_argument("--task", choices=sim.HORIZONS, required=True)
    prompt.set_defaults(func=lambda args: print(policy_prompt(args.task), end=""))
    replay = commands.add_parser("replay", help="check a recorded trajectory from reset")
    replay.add_argument("episode", type=Path, help="episode JSON file or run directory")
    replay.add_argument("--video", type=Path, help="optional new MP4 path")
    replay.set_defaults(func=verify)
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, FileExistsError, FileNotFoundError, sandbox.SandboxUnavailable) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
