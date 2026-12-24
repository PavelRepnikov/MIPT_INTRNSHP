"""Inspect, freeze, run or audit the matched Kits transfer pilot."""

import argparse
import json
from pathlib import Path

from . import plan, study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    cli.add_parser("plan")
    cli.add_parser("freeze")
    cli.add_parser("verify")
    run = cli.add_parser("run")
    run.add_argument("--live-deepseek", type=int, required=True, metavar="60")
    run.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    audit = cli.add_parser("audit")
    for cmd in (run, audit):
        cmd.add_argument("--through", choices=plan.PHASES, default="test")
    audit.add_argument("--root", type=Path, default=plan.ROOT)
    audit.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        out = {"registration": plan.freeze()}
    elif args.action in ("plan", "verify"):
        data = plan.design() if args.action == "plan" else plan.verify()["design"]
        out = {k: data[k] for k in ("study", "request_cap", "editor_requests", "source", "arms")}
        out["search"] = {
            k: data["search"][k]
            for k in ("spec", "repeats", "request_cap", "max_rollouts", "max_diagnostic_replays")
        }
    elif args.action == "audit":
        out = study.execute(args.root, through=args.through, history=not args.without_git)
    else:
        out = study.execute(workers=args.workers, limit=args.live_deepseek, through=args.through)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
