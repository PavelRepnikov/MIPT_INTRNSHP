"""Run, reconstruct or export the autonomous peg insertion experiment."""

import argparse
import multiprocessing
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs

from . import design as d
from . import measure, policy, runner
from .policy import Recipe, require


def demo(root, workers):
    """Two published old layouts. No model or official journal access."""
    scenes = [20, 37]
    plan = {"assessment": scenes, "order_seed": 7}
    stage = "assessment"
    folder = root / stage
    folder.mkdir()
    example = Recipe(
        rear_pct=56,
        looks=2,
        side10=1,
        up10=2,
        height10=2,
        floor_mm=51,
        ramp=13,
        via_mm=64,
        gap_mm=44,
        extra_mm=3,
        carry=14,
        settle=19,
    )
    programs = {
        "incumbent": policy.incumbent(),
        "duplicate": policy.incumbent(),
        "wrapped": policy.controller(policy.INCUMBENT),
        "two_readings": policy.controller(example),
    }
    with (
        records.ActiveTimer(folder) as timer,
        ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=measure.initialize,
        ) as pool,
    ):
        live = runner.Ledger(root, stage, plan, "rehearsal", pool=pool, timer=timer)
        scores = live.batch("test", scenes, programs)
        require(live.batch("test", scenes, programs) == scores, "shared results")
    offline = runner.Ledger(root, stage, plan, "rehearsal")
    for _ in range(2):
        require(offline.batch("test", scenes, programs) == scores, "offline")
    report = offline.finish(scores)
    require(
        report == live.finish(scores)
        and report["executions"] == 6
        and report["assignments"] == 16
        and not report["errors"]
        and scores["incumbent"][0]["win"],
        "demo",
    )
    print("Verified 16 assignments, six complete executions, and offline replay on old layouts.")


def export(path):
    lock, previous, receipts = runner.dependencies("assessment")
    choice = receipts["refine"]["data"]["choice"]
    source = policy.controller(Recipe(**choice["recipe"]))
    require(sandbox.identifier(source) == choice["policy"], "deployment")
    with path.open("xb") as file:
        file.write(source)
    print(f"Saved {lock['id']} choice {choice['policy']} from {previous} to {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "verify"):
        sub.add_parser(name)
    for name in ("collect", "demo"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--workers", type=int, choices=range(1, 7), default=2)
        if name == "collect":
            cmd.add_argument("stage", choices=d.STAGES)
            cmd.add_argument(
                "--live", action="store_true", help="authorize this stage's DeepSeek calls"
            )
    audit = sub.add_parser("audit")
    audit.add_argument("stage", choices=(*d.STAGES, "all"), nargs="?", default="all")
    audit.add_argument("--root", type=Path, default=d.ROOT)
    audit.add_argument(
        "--no-history", action="store_true", help="verify a source export without Git"
    )
    sub.add_parser("deploy").add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for v in ("MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[v] = "1"
    if args.command == "freeze":
        d.freeze()
    elif args.command == "verify":
        print(d.ID, logs.digest(d.verify()))
    elif args.command == "demo":
        with tempfile.TemporaryDirectory() as folder:
            demo(Path(folder), args.workers)
    elif args.command == "collect":
        runner.collect(args.stage, args.workers, args.live)
    elif args.command == "deploy":
        export(args.out)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            receipt = runner.verify_stage(args.root, stage, history=not args.no_history)
            print(stage, receipt["executions"], receipt["head"])


if __name__ == "__main__":
    main()
