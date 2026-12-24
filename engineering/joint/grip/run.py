"""Mine matched failures, search for pickups, validate a rule and test frozen choices."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby

from evaluator import sandbox
from experiments import records
from search import logs

from .. import experiment, measure, runner
from ..aperture.run import difference
from ..policy import require
from ..route import design as route
from ..route.run import mechanics
from . import controller, search
from . import design as d


def identifiers(programs):
    return {k: sandbox.identifier(p) for k, p in programs.items()}


def programs(bases, history, rules):
    roster = {r["slot"]: r["grasp"] for r in history}
    return {
        k: controller.compile_policy(bases["parent"], roster, rule) for k, rule in rules.items()
    }


def scores(book, phase, scenes, variants):
    results = book.batch(phase, scenes, variants)
    return {k: experiment.score(p, results[k], detail=True) for k, p in variants.items()}


def train(lock, book):
    panel, calibration = lock["plan"]["groups"]
    mine = panel["screen"]
    bases = d.bases()
    parent = bases["parent"]
    original = book.batch("screen", mine, {"parent": parent})["parent"]
    census = experiment.score(parent, original, detail=True)
    observed = [controller.frame(book.folder, scene) for scene in mine]
    scenes = search.pairs(mine, observed, census["outcomes"])
    ids = {s: i for i, s in enumerate(mine)}
    groups = search.upper([observed[ids[s]] for s in scenes])
    reference = experiment.score(parent, [original[ids[s]] for s in scenes], detail=True)
    history = [{"slot": 0, "grasp": None, "parent": None, "focus": None, **reference}]
    for slot in range(1, search.SLOTS):
        item = search.propose(history, groups, lock["plan"]["mutation_seed"])
        policy = controller.edit(parent, (), item["grasp"])
        result = scores(book, "screen", scenes, {slot: policy})
        history.append({**item, **result[slot]})
    require(len({r["policy"] for r in history}) == search.SLOTS, "distinct pickups")
    finalists = search.library(history, groups)
    fixed = programs(bases, history, {i: search.constant(i) for i in finalists})
    require(all(sandbox.identifier(p) == history[i]["policy"] for i, p in fixed.items()), "sources")
    fit = calibration["screen"]
    results = scores(book, "screen", fit, fixed)
    rows = [{"slot": i, **results[i]} for i in finalists]
    features = [controller.frame(book.folder, s) for s in fit]
    rules = search.fit(features, rows)
    variants = programs(bases, history, rules)
    validation = scores(book, "validate", panel["validate"], variants)
    return {
        "census": census,
        "observed": observed,
        "matched": scenes,
        "screen": history,
        "finalists": finalists,
        "calibration": rows,
        "features": features,
        "rules": rules,
        "validation": validation,
        "preferred": search.preferred(validation),
        "programs": identifiers({**variants, "prior": bases["prior"]}),
    }


def restore(selection):
    bases = d.bases()
    result = programs(bases, selection["screen"], selection["rules"])
    result["prior"] = bases["prior"]
    require(identifiers(result) == selection["programs"], "locked pickup sources")
    return result


def direct(book, selected, scenes, variants, features, mode):
    """Run the branch by itself and compare all actions, states, milestones and outcomes."""
    slots = [search.choose(selected["rules"][mode], x) for x in features]
    sources = programs(
        {"parent": variants["parent"]},
        selected["screen"],
        {i: search.constant(i) for i in set(slots)},
    )
    matched = {}
    for which, group in groupby(sorted(zip(slots, scenes, strict=True)), key=lambda pair: pair[0]):
        panel = [s for _, s in group]
        program = sources[which]
        book.batch("test", panel, {"direct_" + mode: program})
        for scene in panel:
            matched[scene] = mechanics(book.folder, scene, variants[mode], program)
    return {"slots": slots, "matched": [matched[s] for s in scenes]}


def assess(lock, receipt, book):
    selected = receipt["data"]
    variants = restore(selected)
    scenes = lock["plan"]["assessment"]
    outcomes = scores(book, "test", scenes, variants)
    features = [controller.frame(book.folder, s) for s in scenes]
    checks = {
        k: direct(book, selected, scenes, variants, features, k) for k in ("single", "double")
    }
    preferred = selected["preferred"]
    contrasts = [
        (preferred, "parent"),
        (preferred, "prior"),
        ("parent", "prior"),
        ("double", "parent"),
        ("double", "single"),
        ("double", "fixed"),
        ("single", "parent"),
        ("single", "fixed"),
        ("fixed", "parent"),
    ]
    return {
        "policies": outcomes,
        "preferred": preferred,
        "features": features,
        "direct": checks,
        "comparisons": {
            f"{a}/{b}": difference(outcomes[a], outcomes[b]) for a, b in dict.fromkeys(contrasts)
        },
    }


def reconstruct(root, stage, inputs, **kwargs):
    lock, previous, used, selected = inputs
    book = runner.Ledger(root, stage, lock["plan"], previous, history_layouts=used, **kwargs)
    data = train(lock, book) if stage == "search" else assess(lock, selected, book)
    return book, data


def verify_stage(root, stage, history=True):
    inputs = d.dependencies(stage, history=history)
    ledger, data = reconstruct(root, stage, inputs)
    receipt = ledger.finish(data)
    path = d.RECEIPTS[stage]
    require(logs.read(path) == receipt, "reconstructed pickup stage")
    if history:
        route.before(d.LOCK if stage == "search" else d.RECEIPTS["search"], path)
    return receipt


def collect(stage, workers):
    path = d.RECEIPTS[stage]
    inputs = d.dependencies(stage, runtime=True)
    require(1 <= workers <= inputs[0]["max_workers"] and not path.exists(), "new stage")
    folder = d.ROOT / stage
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(d.ROOT):
        require(not path.exists(), "unsealed pickup receipt")
        if stage == "search":
            require(not (d.ROOT / "assessment").exists(), "choose before testing")
        with (
            records.ActiveTimer(folder) as timer,
            ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=measure.initialize,
            ) as pool,
        ):
            ledger, data = reconstruct(d.ROOT, stage, inputs, pool=pool, timer=timer)
        result = ledger.finish(data)
        require(inputs == d.dependencies(stage, runtime=True), "unchanged pickup inputs")
        again, replayed = reconstruct(d.ROOT, stage, inputs)
        require(result == again.finish(replayed), "second pass")
        logs.write(path, result)
        print(
            f"Pickup {stage} sealed · {result['executions']} runs · {result['commands']} commands"
        )


def export(path, name="preferred"):
    _, _, _, receipt = d.dependencies("assessment")
    selected = receipt["data"]
    key = selected["preferred"] if name == "preferred" else name
    raw = restore(selected)[key]
    with path.open("xb") as file:
        file.write(raw)
    print(key, sandbox.identifier(raw), path)
