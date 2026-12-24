"""Run, reconstruct or export the independently tested timing strategies."""

import argparse
import os
from pathlib import Path

from search import logs

from . import design as d
from . import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "verify"):
        cli.add_parser(name)
    collect = cli.add_parser("collect")
    collect.add_argument("stage", choices=d.STAGES)
    collect.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    audit = cli.add_parser("audit")
    audit.add_argument("stage", choices=(*d.STAGES, "all"), nargs="?", default="all")
    audit.add_argument("--root", type=Path, default=d.ROOT)
    audit.add_argument("--no-history", action="store_true")
    audit.add_argument("--calibration", type=Path, help="Also match the 48 reused starts")
    deploy = cli.add_parser("deploy")
    deploy.add_argument("--out", type=Path, required=True)
    deploy.add_argument(
        "--program", choices=["preferred", "learned", *d.BASES], default="preferred"
    )
    args = parser.parse_args()
    for var in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[var] = "1"
    if args.action == "freeze":
        d.freeze()
    elif args.action == "verify":
        print(d.ID, logs.digest(d.verify()[0]))
    elif args.action == "collect":
        run.collect(args.stage, args.workers)
    elif args.action == "deploy":
        run.export(args.out, args.program)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            receipt = run.verify_stage(args.root, stage, not args.no_history, args.calibration)
            print(stage, receipt["executions"], receipt["head"])


if __name__ == "__main__":
    main()
