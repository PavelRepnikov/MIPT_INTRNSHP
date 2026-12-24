"""Freeze, collect or verify the fixed-program replication."""

import argparse

from . import design, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "collect", "audit"))
    args = parser.parse_args()
    if args.action == "freeze":
        design.freeze()
        print("Registered", design.ID)
    else:
        receipt = run.run(audit=args.action == "audit")
        print("test records", receipt["seal"]["count"], "seal", receipt["seal"]["head"])


if __name__ == "__main__":
    main()
