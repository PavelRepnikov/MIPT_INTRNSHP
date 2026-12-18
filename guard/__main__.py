"""CLI for the prospective branch study. Only collect repairs can issue paid requests."""

import argparse
from pathlib import Path

from . import collect
from . import protocol as d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("freeze")
    sub.add_parser("verify")
    for mode in ("collect", "audit", "rehearse"):
        stage = sub.add_parser(mode)
        stage.add_argument("stage", choices=d.STAGES)
        if mode == "collect":
            stage.add_argument("--live", action="store_true")
        if mode == "rehearse":
            stage.add_argument("directory", type=Path)
            stage.add_argument("--stop-after", type=int)
            stage.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        d.freeze()
        print("Registered", d.ID)
        return
    if args.action == "verify":
        print(d.ID, d.identity()["registration"])
        return
    result = collect.run(
        args.stage,
        live=getattr(args, "live", False),
        audit=(args.action == "audit" or getattr(args, "audit", False)),
        stop=getattr(args, "stop_after", None),
        demo_root=getattr(args, "directory", None),
    )
    if result is None:
        print("Paused. Resume without --stop-after.")
        return
    print(args.stage, "seal", result["seal"]["head"], "records", result["seal"]["count"])
    for key in ("budget", "status", "usage", "positions", "timing"):
        if key in result["data"]:
            print(key, result["data"][key])


if __name__ == "__main__":
    main()
