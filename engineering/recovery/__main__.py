"""CLI for the prospective failure repair experiment."""

import argparse
import json
from pathlib import Path

from . import collect
from . import protocol as p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "verify"):
        sub.add_parser(name)
    for name in ("collect", "audit", "rehearse"):
        stage = sub.add_parser(name)
        stage.add_argument("stage", choices=p.STAGES)
        if name == "collect":
            stage.add_argument("--live", action="store_true", help="Required for paid stages only")
        elif name == "rehearse":
            stage.add_argument("directory", type=Path)
            stage.add_argument("--stop-after", type=int)
            stage.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    if args.action in ("freeze", "verify"):
        record = p.freeze() if args.action == "freeze" else p.verify()
        print(record["id"], record["date_utc"], len(record["materials"]), "inputs")
        print(p.budget(record["plan"], p.LIMIT))
        return
    record = collect.run(
        args.stage,
        live=getattr(args, "live", False),
        audit=args.action == "audit" or getattr(args, "audit", False),
        demo_root=getattr(args, "directory", None),
        stop=getattr(args, "stop_after", None),
    )
    if record is None:
        print("Paused. Resume without --stop-after.")
        return
    print(args.stage, "seal", record["seal"]["head"], flush=True)
    print(
        json.dumps(
            {
                k: v
                for k, v in record["data"].items()
                if k
                in (
                    "timing",
                    "reset_attempts",
                    "lost",
                    "budget",
                    "usage",
                    "status",
                    "dispatch",
                    "executions",
                    "panels",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
