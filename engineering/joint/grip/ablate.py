"""Restore each pickup field independently on every layout using a two-test edit."""

import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from experiments import records
from search import logs
from study import register

from .. import measure, runner
from ..policy import PROJECT, require
from ..route import design as route
from ..route.run import copy_starts, signature
from . import controller, run, search
from . import design as d

ID = "peg-joint-grip-ablation-v1"
ROOT = PROJECT / "runs" / ID
HERE = d.HERE / "ablation"
LOCK = HERE / "registration.json"
STAGE = "assessment"
STAGES = (STAGE,)
RECEIPTS = {STAGE: HERE / "assessment.json"}
MODE = "double"
ORDER = 2026122053
ORIGINAL = asdict(controller.ORIGINAL)


def registration():
    paths = [HERE / "PLAN.md", Path(__file__), PROJECT / "tests/test_joint_ablate.py"]
    return {
        "id": ID,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in paths},
        "pickup_design": logs.digest(logs.read(d.LOCK)),
        "mode": MODE,
        "order_seed": ORDER,
        "original": ORIGINAL,
    }


def freeze():
    require(
        not any(p.exists() for p in (LOCK, ROOT, d.ROOT / STAGE, *d.RECEIPTS.values())),
        "before pickup selection and test",
    )
    require(not register.git("status", "--porcelain"), "clean revision")
    d.verify()
    logs.write(LOCK, registration())


def inputs(*, history, runtime=False):
    lock = logs.read(LOCK)
    require(registration() == lock, "registered pickup ablation")
    design, prior, _, selected = d.dependencies(STAGE, history=history, runtime=runtime)
    assessment = logs.read(d.RECEIPTS[STAGE])
    require(
        assessment["stage"] == STAGE
        and assessment["previous"] == prior
        and assessment["data"]["policies"][MODE]["policy"] == selected["data"]["programs"][MODE],
        "prior pickup test",
    )
    if history:
        route.before(d.LOCK, LOCK)
        route.before(LOCK, d.RECEIPTS["search"])
        route.before(d.RECEIPTS["search"], d.RECEIPTS[STAGE])
    return (
        design["plan"]["assessment"],
        selected["data"],
        assessment,
        logs.digest([logs.digest(lock), logs.digest(assessment)]),
    )


def roster(selection, field):
    """Build fresh settings every time. Never accumulate changes across comparisons."""
    return {
        r["slot"]: None if r["slot"] == 0 else {**r["grasp"], field: ORIGINAL[field]}
        for r in selection["screen"]
    }


def programs(selection):
    parent = run.restore(selection)["parent"]
    rule = selection["rules"][MODE]
    return {
        field: controller.compile_policy(parent, roster(selection, field), rule)
        for field in ORIGINAL
    }


def active(panel, selection, scores):
    """Return one-based layout, seed, first matching feature and selected slot in panel order."""
    rule = selection["rules"][MODE]
    require(len(rule["tests"]) == 2 and rule["default"] == 0, "two-test program")
    result = []
    for i, (s, x, slot) in enumerate(
        zip(panel, scores["features"], scores["direct"][MODE]["slots"], strict=True), 1
    ):
        require(search.choose(rule, x) == slot, "same pickup slot")
        if slot:
            feature = next(k for k, cut, _ in rule["tests"] if x[k] > cut)
            result.append((i, s, ("volume", "reach")[feature], slot))
    return result


def episode(folder, seed, policy):
    return signature(logs.read(measure.path(folder, seed, policy)))


def reference(primary, params):
    panel, selection, test, _ = params
    folder = primary / STAGE
    policy = test["data"]["policies"][MODE]["policy"]
    return [
        {"reset": list(measure.reset(folder, s)), "signature": episode(folder, s, policy)}
        for _, s, _, _ in active(panel, selection, test["data"])
    ]


def subset(row, indices):
    marks = "".join(row["outcomes"][i] for i in indices)
    return {
        "policy": row["policy"],
        "starts": len(marks),
        "wins": marks.count("W"),
        "errors": marks.count("E"),
        "outcomes": marks,
    }


def paired(full, restored, indices):
    if not indices:
        return None
    a, b = subset(full, indices), subset(restored, indices)
    return {
        "full": a["wins"],
        "restored": b["wins"],
        **run.difference(a, b),
    }


def comparison(folder, cases, selection, refs, full, field, restored):
    values = {r["slot"]: r["grasp"] for r in selection["screen"]}
    changed = [values[slot][field] != ORIGINAL[field] for _, _, _, slot in cases]
    mismatches = [
        i
        for (i, s, _, _), flag, ref in zip(cases, changed, refs, strict=True)
        if not flag and episode(folder, s, restored["policy"]) != ref["signature"]
    ]
    return {
        "score": restored,
        "changed": sum(changed),
        "unchanged_mismatches": mismatches,
        "paired": paired(full, restored, range(len(cases))),
        "branches": {
            name: paired(full, restored, [j for j, c in enumerate(cases) if c[2] == name])
            for name in ("volume", "reach")
        },
    }


def reconstruct(root, params, refs, **kwargs):
    panel, selection, test, previous = params
    scores = test["data"]
    cases = active(panel, selection, scores)
    scenes = [s for _, s, _, _ in cases]
    plan = {"assessment": scenes, "order_seed": ORDER}
    book = runner.Ledger(root, STAGE, plan, previous, **kwargs)
    full = subset(scores["policies"][MODE], [i - 1 for i, *_ in cases])
    for (i, s, _, _), ref in zip(cases, refs, strict=True):
        require(
            list(measure.reset(book.folder, s)) == ref["reset"]
            and controller.frame(book.folder, s) == scores["features"][i - 1],
            "same start and camera measurements",
        )
    restored = run.scores(book, "test", scenes, programs(selection)) if scenes else {}
    for s in scenes:
        require(book.layouts[str(s)] == test["layouts"][str(s)], "same physical layout")
    results = {
        field: comparison(book.folder, cases, selection, refs, full, field, row)
        for field, row in restored.items()
    }
    return book, {
        "cases": [list(c) for c in cases],
        "reference": refs,
        "full": full,
        "results": results,
    }


def verify_stage(root, stage, history=True, primary=None):
    require(stage == STAGE, "pickup ablation stage")
    params = inputs(history=history)
    receipt = logs.read(RECEIPTS[stage])
    refs = receipt["data"]["reference"]
    if history:
        route.before(d.RECEIPTS[stage], RECEIPTS[stage])
    if primary is not None:
        require(refs == reference(primary, params), "same reference starts and episodes")
    book, data = reconstruct(root, params, refs)
    require(receipt == book.finish(data), "pickup ablation")
    return receipt


def collect(workers):
    receipt = RECEIPTS[STAGE]
    require(1 <= workers <= 4 and not receipt.exists(), "new pickup ablation")
    params = inputs(history=True, runtime=True)
    folder = ROOT / STAGE
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(ROOT):
        require(not receipt.exists(), "unsealed")
        refs = reference(d.ROOT, params)
        panel, selection, test, _ = params
        scenes = [s for _, s, _, _ in active(panel, selection, test["data"])]
        copy_starts(scenes, d.ROOT / STAGE / "starts", folder / "starts")
        with (
            records.ActiveTimer(folder) as timer,
            ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=measure.initialize,
            ) as pool,
        ):
            book, data = reconstruct(ROOT, params, refs, pool=pool, timer=timer)
        result = book.finish(data)
        require(params == inputs(history=True, runtime=True), "unchanged pickup inputs")
        again, rows = reconstruct(ROOT, params, reference(d.ROOT, params))
        require(result == again.finish(rows), "second pass")
        logs.write(receipt, result)
        print(f"Sealed {result['executions']} trials on {len(scenes)} changed pickups")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    cli.add_parser("freeze")
    cli.add_parser("collect").add_argument("--workers", type=int, default=2)
    audit = cli.add_parser("audit")
    audit.add_argument("--root", type=Path, default=ROOT)
    audit.add_argument("--primary", type=Path, default=d.ROOT)
    audit.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
    elif args.action == "collect":
        collect(args.workers)
    else:
        result = verify_stage(args.root, STAGE, history=not args.no_history, primary=args.primary)
        print(f"Verified {result['assignments']} pickup assignments, {result['executions']} runs")


if __name__ == "__main__":
    main()
