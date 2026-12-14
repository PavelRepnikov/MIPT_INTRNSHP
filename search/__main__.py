"""Evolve sensor-based programs, resume a run or verify the saved winner."""

import argparse
import json
from pathlib import Path

from evaluator.sandbox import SandboxUnavailable

from . import engine, evaluation, logs
from .population import PROMPT_PROFILES, TASKS, Config
from .repair.rules import METHODS


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="start a billed DeepSeek search")
    run.add_argument("--task", choices=TASKS, required=True)
    run.add_argument("--slots", type=int, required=True, help="total proposal budget")
    run.add_argument("--split", choices=["development", "search"], default="development")
    run.add_argument("--scenes", type=int, nargs="+", help="development scenes, default 0 1 2 3")
    run.add_argument("--search-seed", type=int, default=202601)
    run.add_argument("--founders", type=int, default=2)
    run.add_argument(
        "--founders-from",
        type=Path,
        help="reuse initial proposals from a matched transcript, then make billed edits",
    )
    run.add_argument("--elite-size", type=int, default=5)
    run.add_argument("--max-tokens", type=int, default=4096, help="completion cap per proposal")
    run.add_argument(
        "--condition", choices=METHODS, default="clearance", help="edit rule for new searches"
    )
    run.add_argument(
        "--redirect-probability", type=float, help="frozen rate for --condition random"
    )
    run.add_argument(
        "--camera-clearance",
        action="store_true",
        help="include the Panda wrist camera in development peg clearance checks",
    )
    run.add_argument(
        "--placement-entry",
        action="store_true",
        help="measure clearance before the first placement command (requires --camera-clearance)",
    )
    run.add_argument("--prompt-profile", choices=PROMPT_PROFILES)
    run.add_argument(
        "--rank-arrivals",
        action="store_true",
        help="Break native score ties by observed peg arrivals before progress",
    )
    offline = commands.add_parser("reproduce", help="repeat a transcript without any model calls")
    offline.add_argument("transcript", type=Path)
    resume = commands.add_parser("resume", help="continue up to the original budget")
    resume.add_argument("run", type=Path)
    for command in (run, offline):
        command.add_argument("--output", type=Path, required=True, help="new run directory")
    for command in (run, offline, resume):
        command.add_argument("--stop-after", type=int, help="pause after this absolute slot number")
    replay = commands.add_parser("replay", help="verify elite action log and isolated re-execution")
    replay.add_argument("run", type=Path)
    replay.add_argument("--scene", type=int, help="one recorded seed, default all")
    replay.add_argument("--video", type=Path, help="new MP4 for a single scene")
    export = commands.add_parser("export", help="save a completed run as an offline transcript")
    export.add_argument("run", type=Path)
    export.add_argument("--output", type=Path, required=True)
    return cli


def dispatch(args):
    if args.command == "replay":
        return evaluation.verify_elite(args.run, scene=args.scene, video=args.video)
    if args.command == "export":
        return engine.export(args.run, args.output)
    if args.command == "resume":
        root = args.run
    else:
        root = args.output
        if args.command == "run":
            config = Config(
                args.task,
                args.slots,
                args.search_seed,
                args.split,
                tuple(args.scenes or ()),
                args.founders,
                args.elite_size,
                args.max_tokens,
                args.condition,
                args.redirect_probability,
                camera_clearance=args.camera_clearance,
                placement_entry=args.placement_entry,
                prompt_profile=args.prompt_profile,
                rank_arrivals=args.rank_arrivals,
            )
            turns = None
        else:
            transcript = logs.read(args.transcript)
            config = Config(**transcript["config"])
            turns = transcript["turns"]
            if turns is None:
                raise ValueError("Malformed offline transcript")
        if args.stop_after is not None and not 1 <= args.stop_after <= config.slots:
            raise ValueError("Choose a stop boundary within the original slot budget")
        logs.create(root, config, turns, founders_from=getattr(args, "founders_from", None))
    state = engine.advance(root, stop_after=args.stop_after)
    print(json.dumps(state["summary"], indent=2))
    print("Checkpoint", root / "checkpoint.json")


def main():
    cli = parser()
    try:
        dispatch(cli.parse_args())
    except (
        ValueError,
        FileExistsError,
        FileNotFoundError,
        RuntimeError,
        SandboxUnavailable,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
