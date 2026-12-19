"""Train, verify or deploy the additional camera-conditioned strategy."""

import argparse
import multiprocessing
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs
from study import register

from .. import measure, runner
from ..policy import INCUMBENT, START, Recipe, controller, require
from . import design as d
from . import geometry, run


def demo(root):
    """Two public development layouts with present and missing opening measurements."""
    recipes = [START, Recipe(rear_pct=69, looks=2), Recipe(gap_mm=31), INCUMBENT]
    tree = [0, 0, [1, 0, 0, 1], [1, 0, 2, 3]]
    robot = geometry.deploy(tree, [asdict(r) for r in recipes])
    scenes = [20, 37]
    stage = "assessment"
    folder = root / stage
    folder.mkdir()
    with (
        records.ActiveTimer(folder) as timer,
        ProcessPoolExecutor(
            max_workers=1,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=measure.initialize,
        ) as pool,
    ):
        book = runner.Ledger(
            root,
            stage,
            {"assessment": scenes, "order_seed": 7},
            "rehearsal",
            pool=pool,
            timer=timer,
        )
        scores = book.batch("test", scenes, {"adaptive": robot})
        leaves = []
        for scene in scenes:
            leaf = geometry.route(tree, geometry.frame(folder, scene))
            leaves.append(leaf)
            chosen = controller(recipes[leaf])
            book.batch("test", [scene], {"direct": chosen})
            require(run.mechanics(folder, scene, robot, chosen), "same commands and states")
    require(
        leaves == [3, 0] and scores["adaptive"][0]["win"] and not book.finish(scores)["errors"],
        "routing rehearsal",
    )
    print("Both camera decisions reproduced every command and physical state.")


def export(path):
    lock = logs.read(d.LOCK)
    d.dependencies("search")
    register.publication(d.RECEIPTS["search"])
    data = logs.read(d.RECEIPTS["search"])
    require(data["previous"] == logs.digest(lock), "locked decision")
    robot = run.source(lock, data["data"]["selection"])
    require(sandbox.identifier(robot) == data["data"]["adaptive"], "deployment")
    with path.open("xb") as file:
        file.write(robot)
    print(sandbox.identifier(robot), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    for name in ("demo", "freeze", "verify"):
        cli.add_parser(name)
    collect = cli.add_parser("collect")
    collect.add_argument("stage", choices=d.STAGES)
    collect.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    audit = cli.add_parser("audit")
    audit.add_argument("stage", choices=(*d.STAGES, "all"), nargs="?", default="all")
    audit.add_argument("--no-history", action="store_true")
    audit.add_argument("--root", type=Path, default=d.ROOT)
    audit.add_argument("--primary", type=Path, help="Also match the original public reset files")
    cli.add_parser("deploy").add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for var in (
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[var] = "1"
    if args.action == "demo":
        with tempfile.TemporaryDirectory() as folder:
            demo(Path(folder))
    elif args.action == "freeze":
        d.freeze()
    elif args.action == "verify":
        print(d.ID, logs.digest(d.dependencies("search")[0]))
    elif args.action == "collect":
        run.collect(args.stage, args.workers)
    elif args.action == "deploy":
        export(args.out)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            receipt = run.verify_stage(args.root, stage, not args.no_history, args.primary)
            print(stage, receipt["executions"], receipt["head"])


if __name__ == "__main__":
    main()
