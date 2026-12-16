"""Command-line entry point for the peg feedback pilot."""

import argparse
import json
import os
from pathlib import Path


def main():
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[key] = "1"

    from study.workflow import STAGES

    from . import protocol, runner

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("plan")
    commands.add_parser("register")
    check = commands.add_parser("verify")
    check.add_argument("--runtime", action="store_true")
    demo = commands.add_parser("rehearse")
    demo.add_argument("directory", type=Path)
    demo.add_argument("--stop-after", type=int)
    search = commands.add_parser("search")
    search.add_argument("--live", action="store_true", required=True)
    search.add_argument("--stop-after", type=int)
    commands.add_parser("validate")
    commands.add_parser("test")
    audit = commands.add_parser("audit")
    audit.add_argument("--stage", choices=STAGES, default="test")
    audit.add_argument("--rehearsal", type=Path)
    report = commands.add_parser("analyze")
    report.add_argument("out", type=Path)
    report.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    action = args.action
    if action == "plan":
        print(json.dumps(protocol.schedule()["budget"], indent=2))
        return
    if action in ("register", "verify"):
        lock = protocol.freeze() if action == "register" else protocol.verify(runtime=args.runtime)
        print(lock["id"], lock["date_utc"], lock["plan"]["budget"])
        return
    if action == "rehearse":
        for stage in STAGES:
            data = runner.run(
                stage, demo_root=args.directory, stop=args.stop_after if stage == "search" else None
            )
            if data is None:
                print("Paused the development rehearsal. No provider calls.")
                return
        data = runner.run("test", demo_root=args.directory, audit=True)
    elif action == "audit":
        data = runner.run(args.stage, demo_root=args.rehearsal, audit=True)
    elif action == "analyze":
        from .analysis import export

        export(runner.run("test", audit=True), args.out, verify=args.verify)
        return
    else:
        data = runner.run(
            "validation" if action == "validate" else action,
            live=getattr(args, "live", False),
            stop=getattr(args, "stop_after", None),
        )
        if action == "validate":
            print("Commit wrist/selection.json before scoring.")
    if data is None:
        print("Paused after the requested number of proposal slots.")
        return
    print(json.dumps(data["stages"], indent=2))
    print("Shared timing differences", len(data["timing_differences"]))
    if "dispatch" in data:
        print(json.dumps(data["dispatch"], indent=2))


if __name__ == "__main__":
    main()
