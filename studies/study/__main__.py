"""Plan, rehearse and verify the preregistered autonomous discovery study."""

import argparse
import json
from pathlib import Path

from benchmarks import splits

from . import analysis, design, register, workflow


def _print(data):
    print(json.dumps(data, indent=2, allow_nan=False))


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    plan = commands.add_parser("plan", help="show costs without a model or simulator")
    plan.add_argument("--full", action="store_true", help="include groups, seeds and method order")
    verify = commands.add_parser("verify", help="rebuild the registration and verify dependencies")
    verify.add_argument("--history", action="store_true", help="also check full Git history")
    verify.add_argument(
        "--runtime", action="store_true", help="also check machine and clean checkout"
    )
    dry = commands.add_parser(
        "rehearse", help="exercise all stages with saved replies on development layouts"
    )
    dry.add_argument("directory", type=Path)
    dry.add_argument("--stop-after", type=int, help="stop at an absolute proposal count")
    search = commands.add_parser("search", help="Step 10 only, real provider requests")
    search.add_argument("--live", action="store_true", required=True)
    search.add_argument("--stop-after", type=int, help="absolute proposal count across all arms")
    commands.add_parser("validate", help="Step 10 only, select the entire cohort after search")
    commands.add_parser("test", help="Step 10 only, requires the committed selection")
    audit = commands.add_parser("audit", help="reconstruct the journals without simulation")
    audit.add_argument("--stage", choices=workflow.STAGES, default="test")
    analyze = commands.add_parser("analyze", help="write tables and figures from a sealed study")
    analyze.add_argument("directory", type=Path, help="new output directory")
    replay = commands.add_parser("replay", help="reexecute sealed programs inside the evaluator")
    which = replay.add_mutually_exclusive_group(required=True)
    which.add_argument("--job", help="task/seed/method for a single verified test replay")
    which.add_argument("--all", action="store_true", help="reexecute every completed program trial")
    replay.add_argument("--scene", type=int)
    replay.add_argument("--video", type=Path)
    for sub in (audit, analyze, replay):
        sub.add_argument("--rehearsal", type=Path, help="use a software rehearsal directory")
    return parser


def main():
    parser = _parser()
    args = parser.parse_args()
    action = args.action
    if action == "plan":
        plan = design.main_plan()
        _print(plan if args.full else plan["budget"])
        return
    if action == "verify":
        data = register.verify(history=args.history or args.runtime, runtime=args.runtime)
        if splits.build()["scenes"] != data["plan"]["panels"]:
            raise ValueError("Different reproducible scene or kit allocation")
        _print(
            {"revision": data["code_revision"], "scope": data["scope"], **data["plan"]["budget"]}
        )
        return
    if action == "rehearse":
        for stage in workflow.STAGES:
            data = workflow.run(
                stage,
                rehearsal_root=args.directory,
                stop=args.stop_after if stage == "search" else None,
            )
            if data is None or args.stop_after is not None:
                print("Rehearsal paused after search proposals. No provider calls.")
                return
        _print({"rehearsal": True, "usage": analysis.costs(data)})
        return
    if action in ("search", "validate", "test"):
        target = "validation" if action == "validate" else action
        data = workflow.run(target, live=action == "search", stop=getattr(args, "stop_after", None))
        if data is None:
            print("Search paused at an absolute proposal boundary.")
        elif target == "validation":
            print(
                f"Selected {len(data['selection']['programs'])} programs. Commit study/selection.json before testing."
            )
        else:
            _print(data["stages"][target])
        return
    stage = getattr(args, "stage", "test")
    data = workflow.run(stage, rehearsal_root=args.rehearsal, audit=True)
    if action == "audit":
        _print(
            {"stages": data["stages"], "usage": analysis.costs(data) if stage == "test" else None}
        )
    if action == "analyze":
        from . import tables

        summary = tables.export(data, args.directory)
        _print({"study": summary["study"], "scope": summary["scope"], "usage": summary["usage"]})
    if action == "replay":
        from . import replay

        if (
            args.job is None
            and (args.scene is not None or args.video)
            or args.job
            and args.scene is None
        ):
            parser.error("Use --job and --scene together for a single test trial")
        _print(
            replay.check(
                args.rehearsal or register.ROOT,
                data,
                key=args.job,
                scene=args.scene,
                video=args.video,
            )
        )


if __name__ == "__main__":
    main()
