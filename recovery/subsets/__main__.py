"""Run the simulator-only phase experiment or reconstruct its decisions offline."""

import argparse

from . import design, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("freeze")
    for action in ("collect", "audit"):
        commands.add_parser(action).add_argument("stage", choices=design.STAGES)
    args = parser.parse_args()
    if args.action == "freeze":
        design.freeze()
        print("Registered", design.ID)
    else:
        record = run.run(args.stage, audit=args.action == "audit")
        print(args.stage, "records", record["seal"]["count"], "seal", record["seal"]["head"])


if __name__ == "__main__":
    main()
