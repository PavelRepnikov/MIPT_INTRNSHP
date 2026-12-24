"""A matched ablation of the opening estimator's image schedule. No new selection."""

import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from evaluator import protocol, sandbox
from experiments import records
from search import logs
from study import register

from .. import diagnose, experiment, measure, runner
from ..pace import design as pace
from ..policy import PROJECT, require
from ..route.run import copy_starts
from . import design as d
from . import fit, run, trace

ID = "peg-joint-once-v1"
ROOT = PROJECT / "runs" / ID
HERE = d.HERE / "schedule"
LOCK = HERE / "registration.json"
STAGE = "assessment"
STAGES = (STAGE,)
RECEIPTS = {STAGE: HERE / "assessment.json"}
PANELS = {"original": (d, "selected"), "independent": (pace, "parent")}
SINGLE = fit.Fit(2, 0)
MULTI = fit.Fit(2)


def program():
    choice = logs.read(d.RECEIPTS["search"])["data"]
    base = d.bases(logs.read(d.LOCK))["selected"]
    sources = {}
    for slot, spec in ((2, MULTI), (5, SINGLE)):
        entry = choice["screen"][slot]
        source = fit.compile_policy(base, spec)
        require(
            entry["slot"] == slot
            and entry["fit"] == asdict(spec)
            and entry["policy"] == sandbox.identifier(source),
            "unchanged candidate",
        )
        sources[slot] = source
    require(choice["choice"]["slot"] == 2, "original choice")
    return sources[5]


def registration():
    paths = [
        HERE / "PLAN.md",
        Path(__file__),
        Path(trace.__file__),
        PROJECT / "tests/test_joint_once.py",
    ]
    return {
        "id": ID,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in paths},
        "opening_selection": logs.digest(logs.read(d.RECEIPTS["search"])),
        "original_test": logs.digest(logs.read(d.RECEIPTS[STAGE])),
        "timing_design": logs.digest(logs.read(pace.LOCK)),
        "first": sandbox.identifier(program()),
        "repeated": logs.read(d.RECEIPTS["search"])["data"]["choice"]["policy"],
    }


def freeze():
    require(
        not any(p.exists() for p in (LOCK, ROOT, pace.ROOT / STAGE, pace.RECEIPTS[STAGE])),
        "before timing assessment",
    )
    require(not register.git("status", "--porcelain"), "clean revision")
    logs.write(LOCK, registration())


def inputs(*, history, runtime=False):
    lock = logs.read(LOCK)
    require(registration() == lock, "fixed image schedules")
    if history:
        d.before(d.RECEIPTS[STAGE], LOCK)
        d.before(LOCK, pace.RECEIPTS[STAGE])
    panels = {}
    for key, (study, method) in PANELS.items():
        design, previous, *_ = study.dependencies(STAGE, history=history, runtime=runtime)
        test = logs.read(study.RECEIPTS[STAGE])
        reference = test["data"]["policies"][method]
        require(
            test["previous"] == previous and reference["policy"] == lock["repeated"], "reference"
        )
        panels[key] = (design["plan"]["assessment"], test, reference)
    previous = logs.digest([logs.digest(lock), logs.digest(panels["independent"][1])])
    return panels, previous


def pickup(folder, seed, policy):
    ep = diagnose.trajectory(folder, seed, policy)["episode"]
    return logs.digest([ep["actions"][:46], ep["state_hashes"][:47]])


def eligible(panels, roots):
    """Filter original sensor frames, independently of any recorded outcomes."""
    result = {}
    for key, (seeds, _, ref) in panels.items():
        folder = roots[key] / STAGE
        keep = run.opportunities(folder, seeds)
        result[key] = {
            str(s): {
                "reset": list(measure.reset(folder, s)),
                "prefix": pickup(folder, s, ref["policy"]),
            }
            for s in keep
        }
    require(
        list(map(int, result["original"])) == panels["original"][1]["data"]["eligible"],
        "same opening subset",
    )
    return result


def estimate(folder, seed):
    raw = (folder / "starts" / f"{seed}.bin").read_bytes()
    observer = trace.Readings(SINGLE)
    observer.observe(protocol.decode(raw[96:], False))
    return observer.packet()["aim"]


def reconstruct(root, panels, previous, cases, **kwargs):
    scenes = [int(s) for key in PANELS for s in cases[key]]
    require(len(scenes) == len(set(scenes)), "distinct starts")
    plan = {"assessment": scenes, "order_seed": 2026122050}
    book = runner.Ledger(root, STAGE, plan, previous, **kwargs)
    source = program()
    rows = {}
    for key, (seeds, test, ref) in panels.items():
        selected = cases[key]
        subset = [s for s in seeds if str(s) in selected]
        require(subset == list(map(int, selected)), "panel order")
        if not subset:
            rows[key] = None
            continue
        for s in subset:
            require(list(measure.reset(book.folder, s)) == selected[str(s)]["reset"], "same camera")
        aims = [estimate(book.folder, s) for s in subset]
        outcomes = book.batch("test", subset, {"once": source})["once"]
        single = experiment.score(source, outcomes, detail=True)
        for s in subset:
            require(book.layouts[str(s)] == test["layouts"][str(s)], "same physical layout")
        changes = [
            s
            for s in subset
            if pickup(book.folder, s, single["policy"]) != selected[str(s)]["prefix"]
        ]
        marks = "".join(ref["outcomes"][seeds.index(s)] for s in subset)
        multi = {
            "policy": ref["policy"],
            "starts": len(marks),
            "wins": marks.count("W"),
            "errors": marks.count("E"),
            "outcomes": marks,
        }
        rows[key] = {
            "layout": [seeds.index(s) + 1 for s in subset],
            "first_aim_mm": aims,
            "pickup_mismatches": changes,
            "single": single,
            "multi": multi,
            "paired": run.difference(multi, single),
        }
    return book, {"cases": cases, "panels": rows}


def verify_stage(root, stage, history=True, roots=None):
    require(stage == STAGE, "diagnostic stage")
    params = inputs(history=history)
    receipt = logs.read(RECEIPTS[stage])
    cases = receipt["data"]["cases"]
    if history:
        d.before(pace.RECEIPTS[stage], RECEIPTS[stage])
    if roots:
        require(cases == eligible(params[0], roots), "all eligible frames and reference prefixes")
    book, data = reconstruct(root, *params, cases)
    require(receipt == book.finish(data), "schedule comparison")
    return receipt


def collect(workers):
    receipt = RECEIPTS[STAGE]
    require(1 <= workers <= 4 and not receipt.exists(), "new comparison")
    params = inputs(history=True, runtime=True)
    roots = {k: study.ROOT for k, (study, _) in PANELS.items()}
    folder = ROOT / STAGE
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(ROOT):
        require(not receipt.exists(), "unsealed")
        cases = eligible(params[0], roots)
        for key in PANELS:
            copy_starts(
                list(map(int, cases[key])), roots[key] / STAGE / "starts", folder / "starts"
            )
        with (
            records.ActiveTimer(folder) as timer,
            ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=measure.initialize,
            ) as pool,
        ):
            book, data = reconstruct(ROOT, *params, cases, pool=pool, timer=timer)
        result = book.finish(data)
        require(params == inputs(history=True, runtime=True), "unchanged inputs")
        again, rows = reconstruct(ROOT, *params, cases)
        require(result == again.finish(rows), "second pass")
        logs.write(receipt, result)
        print(f"Sealed {result['executions']} first-image trials")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    cli.add_parser("freeze")
    cli.add_parser("collect").add_argument("--workers", type=int, default=2)
    audit = cli.add_parser("audit")
    audit.add_argument("--root", type=Path, default=ROOT)
    audit.add_argument("--opening", type=Path, default=d.ROOT)
    audit.add_argument("--timing", type=Path, default=pace.ROOT)
    audit.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
    elif args.action == "collect":
        collect(args.workers)
    else:
        roots = {"original": args.opening, "independent": args.timing}
        result = verify_stage(args.root, STAGE, history=not args.no_history, roots=roots)
        print(f"Verified the schedule comparison on {result['executions']} eligible layouts")


if __name__ == "__main__":
    main()
