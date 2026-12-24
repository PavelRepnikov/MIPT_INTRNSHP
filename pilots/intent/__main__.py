"""Third pilot. Live DeepSeek generation is restricted to the registered fork command."""

import argparse
import json
from pathlib import Path

from . import plan, study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    for name in ("plan", "freeze", "verify"):
        cli.add_parser(name)
    for name in ("run", "seal", "audit", "history"):
        sub = cli.add_parser(name)
        sub.add_argument(
            "--through", choices=plan.PHASES, required=name in ("run", "seal"), default="test"
        )
        if name == "run":
            sub.add_argument("--workers", type=int, choices=range(1, 7), default=4)
            sub.add_argument("--live-deepseek", type=int, choices=(plan.CAP,))
        elif name == "audit":
            sub.add_argument("--root", type=Path, default=plan.ROOT)
            sub.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        result = {"registration": plan.freeze()}
    elif args.action in ("plan", "verify"):
        item = plan.design() if args.action == "plan" else plan.verify()["design"]
        result = {k: item[k] for k in ("study", "arms", "request_cap", "source_reports", "order")}
        result["search"] = {
            k: item["search"][k]
            for k in ("spec", "repeats", "max_rollouts", "max_diagnostic_replays")
        }
    elif args.action == "run":
        result = study.execute(workers=args.workers, limit=args.live_deepseek, through=args.through)
    elif args.action == "seal":
        result = study.seal(plan.ROOT, args.through)
    elif args.action == "history":
        result = plan.history(args.through)
    else:
        result = study.execute(args.root, history=not args.without_git, through=args.through)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
