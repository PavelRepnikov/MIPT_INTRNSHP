"""Reproduce the peg rewind experiment without contacting a model provider."""

import argparse
import os
import tempfile
from pathlib import Path

from search import logs

from . import design as d
from . import engine, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("extract", "freeze", "verify", "demo"):
        sub.add_parser(name)
    collect = sub.add_parser("collect")
    collect.add_argument("stage", choices=d.STAGES)
    collect.add_argument("--workers", type=int, choices=range(1, 9), default=6)
    audit = sub.add_parser("audit")
    audit.add_argument("stage", choices=(*d.STAGES, "all"), default="all", nargs="?")
    audit.add_argument("--root", type=Path, default=d.ROOT)
    audit.add_argument(
        "--no-history", action="store_true", help="verify a source export without Git"
    )
    args = parser.parse_args()
    for v in ("MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[v] = "1"
    if args.command == "extract":
        d.extract()
    elif args.command == "freeze":
        d.freeze()
    elif args.command == "verify":
        print(d.ID, logs.digest(d.verify()))
    elif args.command == "demo":
        with tempfile.TemporaryDirectory() as folder:
            engine.rehearse(Path(folder))
    elif args.command == "collect":
        run.collect(args.stage, args.workers)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            receipt, _ = run.verify_stage(args.root, stage, not args.no_history)
            print(stage, receipt["executions"], receipt["head"])


if __name__ == "__main__":
    main()
