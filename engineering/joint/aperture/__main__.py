"""Choose and verify a guarded estimate of the opening without model access."""

import argparse
import multiprocessing
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs
from study import register

from .. import design as primary
from .. import measure, runner
from ..policy import Recipe, controller, incumbent, require
from ..route.run import mechanics
from . import design as d
from . import fit, run


def demo(root):
    """Two earlier starts. Rehearse both parents away from the study journals."""
    scenes = [20, 37]
    stage = "assessment"
    folder = root / stage
    folder.mkdir()
    chosen = logs.read(primary.RECEIPTS["refine"])["data"]["choice"]
    parents = {"original": incumbent(), "challenger": controller(Recipe(**chosen["recipe"]))}
    programs = parents.copy()
    for k, parent in parents.items():
        programs.update({f"{k}/{i}": fit.compile_policy(parent, fit.Fit(i)) for i in range(5)})
    with (
        records.ActiveTimer(folder) as timer,
        ProcessPoolExecutor(
            max_workers=1,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=measure.initialize,
        ) as pool,
    ):
        ledger = runner.Ledger(
            root, stage, {"assessment": scenes, "order_seed": 1}, "demo", pool=pool, timer=timer
        )
        scores = ledger.batch("test", scenes, programs)
    require(
        not ledger.finish(scores)["errors"] and scores["original"][0]["win"], "estimator sandbox"
    )
    require(run.opportunities(folder, scenes) == [37], "eligibility")
    require(
        all(mechanics(folder, 20, p, parents[k.split("/")[0]]) for k, p in programs.items()),
        "unaffected commands",
    )
    print("All five rules ran with both parents and kept every command on layout 20.")


def export(path, parent):
    lock = d.dependencies("search")[0]
    register.publication(d.RECEIPTS["search"])
    chosen = logs.read(d.RECEIPTS["search"])
    require(chosen["previous"] == logs.digest(lock), "fit")
    source = run.sources(d.bases(lock), chosen["data"]["choice"]["fit"])[parent]
    require(sandbox.identifier(source) == chosen["data"]["patched"][parent], "deployment")
    with path.open("xb") as file:
        file.write(source)
    print(sandbox.identifier(source), path)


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
    audit.add_argument("--primary", type=Path, help="Match the complete original input panels")
    deploy = cli.add_parser("deploy")
    deploy.add_argument("--out", type=Path, required=True)
    deploy.add_argument("--parent", choices=["selected", "incumbent"], default="selected")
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
        export(args.out, args.parent)
    else:
        for stage in d.STAGES if args.stage == "all" else (args.stage,):
            receipt = run.verify_stage(args.root, stage, not args.no_history, args.primary)
            print(stage, receipt["executions"], receipt["head"])


if __name__ == "__main__":
    main()
