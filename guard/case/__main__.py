"""Register, collect or reconstruct the three-program branch comparison."""

import argparse

from . import design, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "collect", "audit"))
    args = parser.parse_args()
    if args.action == "freeze":
        design.freeze()
        print("Registered", design.ID)
    elif args.action == "verify":
        print(design.ID, design.identity()["registration"])
    else:
        receipt = run.run(audit=args.action == "audit")
        print("Sealed", receipt["seal"]["count"], receipt["seal"]["head"])


if __name__ == "__main__":
    main()
