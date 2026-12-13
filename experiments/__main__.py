"""Plan, run, resume and compare development experiments over isolated robot programs."""

import argparse
import json
from pathlib import Path

from evaluator.sandbox import SandboxUnavailable

from . import comparison, config, records, report, runner


def parser():
    cli = argparse.ArgumentParser(prog="python -m experiments", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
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
    rebuild = commands.add_parser(
        "report", help="rebuild Markdown, CSV and SVG without running searches"
    )
    note = commands.add_parser("conclude", help="append one interpretation to a finished study")
    for item in (resume, check, rebuild, note):
        item.add_argument("root", type=Path, help="experiment directory")
    for name in ("analysis", "finding", "next-hypothesis"):
        note.add_argument(f"--{name}", required=True)
    history = commands.add_parser("history", help="list experiment directories and progress")
    history.add_argument(
        "parent", type=Path, nargs="?", default=records.REPO / "runs" / "experiments"
    )
    compare = commands.add_parser(
        "compare", help="compare two finished experiments across revisions"
    )
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    for item in (history, compare):
        item.add_argument("--json", action="store_true")
    return cli


def dispatch(args):
    match args.command:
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
            _, result = records.results(args.root)
            records.conclusion(args.root, result)
            print("Verified", args.root)
        case "report":
            print("Report", report.render(args.root))
        case "conclude":
            records.conclude(args.root, args.analysis, args.finding, args.next_hypothesis)
            print("Report", report.render(args.root))
        case "compare":
            data = comparison.compare(args.before, args.after)
            print(json.dumps(data, indent=2) if args.json else comparison.markdown(data))


def main():
    cli = parser()
    try:
        dispatch(cli.parse_args())
    except (ValueError, TypeError, OSError, RuntimeError, SandboxUnavailable) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
