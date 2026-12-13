"""Plan, run, resume and compare development experiments over isolated robot programs."""

import argparse
import json
from pathlib import Path

from evaluator.sandbox import SandboxUnavailable

from . import (
    audit,
    branches,
    comparison,
    config,
    dashboard,
    paired,
    parents,
    records,
    report,
    runner,
    selection,
)


def parser():
    cli = argparse.ArgumentParser(prog="python -m experiments", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    branches.register(commands)
    plan = commands.add_parser("plan", help="validate inputs and print the cost ceiling")
    run = commands.add_parser("run", help="start a new experiment")
    for item in (plan, run):
        item.add_argument("spec", type=Path, help="experiment JSON")
    run.add_argument("--output", type=Path, help="fresh directory, default runs/experiments/ID")
    resume = commands.add_parser("resume", help="continue from the saved schedule")
    for item in (run, resume):
        item.add_argument(
            "--live", action="store_true", help="allow billed calls for a live design"
        )
        item.add_argument(
            "--stop-after", type=int, help="pause after this many total proposal slots"
        )
    check = commands.add_parser("verify", help="check the completed result and raw evidence")
    check.add_argument(
        "--audit", action="store_true", help="rebuild scores and selections from episode journals"
    )
    replay = commands.add_parser(
        "replay", help="verify a selected program and its recorded actions"
    )
    export = commands.add_parser(
        "export",
        help="recover a selected controller from a finished experiment or numerical tables",
    )
    export.add_argument("root", type=Path, help="experiment directory or published *-runs.csv")
    export.add_argument("--output", type=Path, required=True, help="new .py file for the evaluator")
    for item in (replay, export):
        item.add_argument("--job", required=True, help="task/seed/method as shown by plan")
    replay.add_argument("--scene", type=int, required=True, help="a recorded research scene")
    replay.add_argument("--video", type=Path, help="write the verified replay to a new MP4")
    cohort = commands.add_parser(
        "parents",
        help="audit phase-only decisions and freeze first eligible parent prompts offline",
    )
    cohort.add_argument("root", type=Path, help="completed experiment directory")
    cohort.add_argument("--task", help="choose one task from a multi-task run")
    cohort.add_argument("--output", type=Path, help="new JSON file with sources and paired prompts")
    cohort.add_argument("--reference", type=Path, help="check a previously frozen cohort")
    rebuild = commands.add_parser(
        "report", help="rebuild Markdown, CSV and SVG without running searches"
    )
    note = commands.add_parser("conclude", help="append one interpretation to a finished study")
    for item in (resume, check, replay, rebuild, note):
        item.add_argument("root", type=Path, help="experiment directory")
    for name in ("analysis", "finding", "next-hypothesis"):
        note.add_argument(f"--{name}", required=True)
    history = commands.add_parser("history", help="list experiment directories and progress")
    board = commands.add_parser("dashboard", help="build an offline interactive HTML snapshot")
    for item in (history, board):
        item.add_argument(
            "parent", type=Path, nargs="?", default=records.REPO / "runs" / "experiments"
        )
    board.add_argument("--output", type=Path, help="default PARENT/index.html")
    compare = commands.add_parser(
        "compare", help="compare two finished experiments across revisions"
    )
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    pairs = commands.add_parser(
        "paired", help="compare methods by seed, averaging matched experiments equally"
    )
    pairs.add_argument("roots", type=Path, nargs="+", help="completed experiment directories")
    pairs.add_argument("--method", required=True, help="focal method to compare against the others")
    pairs.add_argument("--task", help="select one task for multi-task runs")
    for item in (history, compare, pairs):
        item.add_argument("--json", action="store_true")
    return cli


def dispatch(args):
    match args.command:
        case "branches":
            branches.dispatch(args)
        case "plan":
            plan, _ = config.read(args.spec)
            print(json.dumps(plan.summary(), indent=2))
        case "run" | "resume":
            kwargs = {"live": args.live, "stop_after": args.stop_after}
            if args.command == "run":
                root, result = runner.start(args.spec, args.output, **kwargs)
            else:
                root = args.root
                result = runner.advance(root, **kwargs)
            if result is None:
                print("Paused", root)
            else:
                print(json.dumps(result["usage"], indent=2))
                print("Report", report.render(root))
        case "dashboard":
            print("Dashboard", dashboard.render(args.parent, args.output))
        case "history":
            rows = records.history(args.parent)
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                for row in rows:
                    status = "complete" if row["finished"] else "in progress"
                    print(
                        row["created"],
                        row["mode"],
                        status,
                        f"{row['proposals']}/{row['total']}",
                        row["path"],
                    )
        case "verify":
            if args.audit:
                print(json.dumps(audit.audit(args.root), indent=2))
            else:
                _, result = records.results(args.root)
                records.conclusion(args.root, result)
            print("Verified", args.root)
        case "export":
            policy = selection.export(args.root, args.job, args.output)
            print(f"Exported {policy} to {args.output}")
        case "replay":
            saved = runner.replay(args.root, args.job, args.scene, args.video)
            print(
                f"Verified {args.job}, scene {args.scene}, {saved.outcome} after {len(saved.actions)} actions"
            )
        case "report":
            print("Report", report.render(args.root))
        case "parents":
            summary = parents.freeze(
                args.root, args.task, output=args.output, reference=args.reference
            )
            print(json.dumps(summary, indent=2))
        case "conclude":
            records.conclude(args.root, args.analysis, args.finding, args.next_hypothesis)
            print("Report", report.render(args.root))
        case "compare":
            data = comparison.compare(args.before, args.after)
            print(json.dumps(data, indent=2) if args.json else comparison.markdown(data))
        case "paired":
            data = paired.paired(args.roots, args.method, args.task)
            print(json.dumps(data, indent=2) if args.json else paired.markdown(data))


def main():
    cli = parser()
    try:
        dispatch(cli.parse_args())
    except (ValueError, TypeError, OSError, RuntimeError, SandboxUnavailable) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
