"""Collect paired simulations or rebuild every timing decision from a journal."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor

from evaluator import sandbox
from experiments import records
from search import logs
from study import register

from .. import experiment, measure, runner
from ..aperture.run import difference
from ..policy import require
from ..route import design as route
from ..route.run import copy_starts, signature
from . import design as d
from . import search
from .controller import Pace, compile_policy

CONTRASTS = (
    ("learned", "parent"),
    ("learned", "feedback"),
    ("learned", "wait"),
    ("feedback", "parent"),
    ("wait", "parent"),
    ("parent", "challenger"),
    ("repaired_prior", "prior"),
    ("challenger", "prior"),
    ("parent", "repaired_prior"),
    ("learned", "prior"),
    ("learned", "repaired_prior"),
)


def source(bases, item):
    if item["origin"] in search.FIXED:
        return bases[item["origin"]]
    return compile_policy(bases["parent"], Pace(**item["pace"]))


def programs(bases, choice):
    result = {**bases, "learned": source(bases, choice["learned"])}
    require(sandbox.identifier(result["learned"]) == choice["learned"]["policy"], "timing choice")
    return result


def preferred(choice):
    key = choice["preferred"]["origin"]
    return key if key in search.FIXED else "learned"


def train(lock, book):
    panel = lock["plan"]["groups"][0]
    bases = d.bases()
    repeated = logs.read(route.RECEIPTS["search"])

    def evaluate(stage, items):
        entries = {item["slot"]: source(bases, item) for item in items}
        results = book.batch(stage, panel[stage], entries)
        return [
            {
                **item,
                **experiment.score(entries[item["slot"]], results[item["slot"]], detail=True),
            }
            for item in items
        ]

    history = []
    for _ in range(search.SLOTS):
        candidate = search.propose(history, lock["plan"]["mutation_seed"])
        history.extend(evaluate("screen", [candidate]))
    require(
        history[0]["outcomes"] == "-W" * 24
        and all(book.layouts[str(s)] == repeated["layouts"][str(s)] for s in panel["screen"]),
        "unchanged matched development subset",
    )
    validation = evaluate("validate", search.finalists(history))
    picked = search.choose(validation)
    selected = preferred(picked)
    policies = {k: sandbox.identifier(p) for k, p in programs(bases, picked).items()}
    require(policies[selected] == picked["preferred"]["policy"], "preferred program")
    return {
        "screen": history,
        "validate": validation,
        "choice": picked,
        "preferred": selected,
        "programs": policies,
    }


def assess(lock, selection, book):
    choice = selection["data"]
    sources = programs(d.bases(), choice["choice"])
    require(
        {k: sandbox.identifier(p) for k, p in sources.items()} == choice["programs"],
        "same seven programs",
    )
    result = book.batch("test", lock["plan"]["assessment"], sources)
    outcomes = {k: experiment.score(p, result[k], detail=True) for k, p in sources.items()}
    keys = list(CONTRASTS)
    for k in ("parent", "prior", "repaired_prior"):
        pair = (choice["preferred"], k)
        if pair not in keys:
            keys.append(pair)
    return {
        "policies": outcomes,
        "preferred": choice["preferred"],
        "comparisons": {f"{a}/{b}": difference(outcomes[a], outcomes[b]) for a, b in keys},
    }


def reconstruct(root, stage, inputs, **kwargs):
    lock, previous, used, selected = inputs
    book = runner.Ledger(root, stage, lock["plan"], previous, history_layouts=used, **kwargs)
    data = train(lock, book) if stage == "search" else assess(lock, selected, book)
    return book, data


def check_replays(root, calibration, lock, book):
    """The repaired parent must preserve all 48 original development trajectories."""
    for scene in lock["plan"]["groups"][0]["screen"]:
        a = measure.path(root / "search", scene, lock["programs"]["parent"])
        b = measure.path(calibration / "search", scene, lock["programs"]["challenger"])
        require(
            measure.reset(calibration / "search", scene) == book.resets[scene]
            and signature(logs.read(a)) == signature(logs.read(b)),
            "same calibration trajectory",
        )


def verify_stage(root, stage, history=True, calibration=None):
    inputs = d.dependencies(stage, history=history)
    ledger, data = reconstruct(root, stage, inputs)
    receipt = ledger.finish(data)
    path = d.RECEIPTS[stage]
    require(logs.read(path) == receipt, "reconstructed timing stage")
    if history:
        route.before(d.LOCK if stage == "search" else d.RECEIPTS["search"], path)
        route.before(d.main.RECEIPTS["assessment"], path)
    if calibration is not None and stage == "search":
        check_replays(root, calibration, inputs[0], ledger)
    return receipt


def collect(stage, workers):
    path = d.RECEIPTS[stage]
    inputs = d.dependencies(stage, runtime=True)
    require(1 <= workers <= inputs[0]["max_workers"] and not path.exists(), "new stage")
    folder = d.ROOT / stage
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(d.ROOT):
        require(not path.exists(), "unsealed timing receipt")
        if stage == "search":
            require(not (d.ROOT / "assessment").exists(), "choose before testing")
            copy_starts(
                inputs[0]["plan"]["groups"][0]["screen"],
                route.ROOT / "search/starts",
                folder / "starts",
            )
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
        require(inputs == d.dependencies(stage, runtime=True), "unchanged timing inputs")
        again, replayed = reconstruct(d.ROOT, stage, inputs)
        require(result == again.finish(replayed), "second pass")
        if stage == "search":
            check_replays(d.ROOT, route.ROOT, inputs[0], again)
        logs.write(path, result)
        print(
            f"Timing {stage} sealed · {result['executions']} runs · {result['commands']} commands"
        )


def export(path, name="preferred"):
    _, _, _, receipt = d.dependencies("assessment")
    register.publication(d.RECEIPTS["search"])
    selected = receipt["data"]
    key = selected["preferred"] if name == "preferred" else name
    raw = programs(d.bases(), selected["choice"])[key]
    require(sandbox.identifier(raw) == selected["programs"][key], "deployed strategy")
    with path.open("xb") as file:
        file.write(raw)
    print(key, sandbox.identifier(raw), path)
