"""Inspect the discovery pilot or run one auditable stage."""

import argparse
import json
from pathlib import Path

from search import logs

from . import design as d
from . import prompts, registry, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("plan")
    preview = sub.add_parser("prompt")
    preview.add_argument("task", choices=d.TASKS)
    sub.add_parser("freeze")
    sub.add_parser("verify")
    execute = sub.add_parser("run")
    execute.add_argument("stage", choices=d.STAGES)
    execute.add_argument("--workers", type=int, default=4, choices=range(1, 7))
    execute.add_argument(
        "--live-deepseek",
        action="store_true",
        help="Enable billed calls in the single registered ledger",
    )
    audit = sub.add_parser("audit")
    audit.add_argument("stage", choices=(*d.STAGES, "all"), nargs="?", default="all")
    audit.add_argument("--root", type=Path, default=d.ROOT)
    audit.add_argument(
        "--snapshot", action="store_true", help="Verify data without checking Git order"
    )
    args = parser.parse_args()
    if args.action == "plan":
        print(
            json.dumps(
                {k: v for k, v in d.plan().items() if k not in ("slots", "layouts")}, indent=2
            )
        )
    elif args.action == "prompt":
        data = prompts.request(d.Slot(args.task, "prefix", 1), {})
        for message in data["body"]["messages"]:
            print(message["content"], "\n")
    elif args.action == "freeze":
        registry.freeze()
    elif args.action == "verify":
        print("Verified", d.ID, logs.digest(registry.verify()))
    elif args.action == "run":
        run.collect_stage(args.stage, workers=args.workers, online=args.live_deepseek)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            run.collect_stage(stage, args.root, history=not args.snapshot)


if __name__ == "__main__":
    main()
