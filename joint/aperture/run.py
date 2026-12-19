"""Search only on previously unresolved development starts, then test on every new start."""

import multiprocessing
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict

from evaluator import protocol, sandbox
from experiments import records
from search import logs

from .. import design as main
from .. import evolution, experiment, measure, runner, stats
from ..policy import require
from ..route.run import copy_starts
from . import design as d
from .fit import FIELDS, Fit, compile_policy, eligible

CONTROLS = ("retry", "center")


def initial():
    return [Fit(0), Fit(1), *[Fit(k, w) for w in (2, 0) for k in (2, 3, 4)]]


def propose(history, seed):
    slot = len(history)
    if slot < len(initial()):
        return initial()[slot], None
    rng = random.Random(f"{seed}/{slot}")
    prior = {Fit(**r["fit"]) for r in history}
    for _ in range(256):
        parent = None
        if slot < d.INITIAL:
            values = {k: rng.randint(*v) for k, v in FIELDS.items()}
            values["rule"] = rng.randint(2, 4)
        else:
            top = sorted(history[1:], key=evolution.rank)[:3]
            parent = rng.choices(top, weights=(3, 2, 1))[0]["slot"]
            old = history[parent]["fit"]
            values = old.copy()
            for k in rng.sample(list(FIELDS), 2):
                lo, hi = FIELDS[k]
                values[k] = rng.randint(1 if k == "rule" else lo, hi)
        if values["rule"] == 1:
            values["size10"] = 0
        if not values["window"]:
            values["merge"] = 1
        if parent is not None and sum(values[k] != old[k] for k in values) != 2:
            continue
        fit = Fit(**values)
        if fit not in prior:
            return fit, parent
    raise ValueError("No unused estimator")


def opportunities(folder, seeds):
    result = []
    for s in seeds:
        raw = (folder / "starts" / f"{s}.bin").read_bytes()
        if eligible(protocol.decode(raw[96:], False)):
            result.append(s)
    return result


def finalists(screen):
    return [*screen[:2], *evolution.elite(screen[2:], d.FINALISTS - 2)]


def sources(bases, spec):
    return {k: compile_policy(base, Fit(**spec)) for k, base in bases.items()}


def search(lock, ledger):
    plan = lock["plan"]
    group = plan["groups"][0]
    parents = d.bases(lock)
    for s, case in lock["cases"].items():
        require(list(measure.reset(ledger.folder, int(s))) == case["reset"], "same training frame")
    for seeds in group.values():
        require(opportunities(ledger.folder, seeds) == seeds, "unresolved starts")

    def test(panel, candidates):
        programs = {
            r["slot"]: compile_policy(parents["selected"], Fit(**r["fit"])) for r in candidates
        }
        scores = ledger.batch(panel, group[panel], programs)
        return [
            {**r, **experiment.score(programs[r["slot"]], scores[r["slot"]], detail=True)}
            for r in candidates
        ]

    history = []
    for slot in range(plan["slots"]):
        spec, parent = propose(history, plan["mutation_seed"])
        row = {"slot": slot, "parent": parent, "fit": asdict(spec)}
        history.extend(test("screen", [row]))
    validation = test("validate", finalists(history))
    choice = min(validation, key=evolution.rank)
    programs = sources(parents, choice["fit"])
    identities = {k: sandbox.identifier(p) for k, p in programs.items()}
    require(identities["selected"] == choice["policy"], "validated program")
    return {"screen": history, "validate": validation, "choice": choice, "patched": identities}


def difference(a, b):
    return stats.contrasts((stats.successes(a) - stats.successes(b))[None, :])


def assess(lock, selected, tested, ledger):
    scenes = lock["plan"]["assessment"]
    base = d.bases(lock)
    programs = sources(base, selected["data"]["choice"]["fit"])
    require(
        {k: sandbox.identifier(p) for k, p in programs.items()} == selected["data"]["patched"],
        "test programs",
    )
    missing = opportunities(ledger.folder, scenes)
    original = tested["data"]["policies"]
    results = ledger.batch("test", scenes, programs)
    policies = {k: experiment.score(p, results[k], detail=True) for k, p in programs.items()}
    for k in policies:
        require(original[k]["policy"] == lock["bases"][k], "unchanged reference")
    extras = {}
    if missing:
        controls = {
            k: compile_policy(base["selected"], fit)
            for k, fit in zip(CONTROLS, initial()[:2], strict=True)
        }
        extra = ledger.batch("test", missing, controls)
        extras = {k: experiment.score(p, extra[k], detail=True) for k, p in controls.items()}
    return {
        "policies": policies,
        "eligible": missing,
        "controls": extras,
        "paired": {k: difference(p, original[k]) for k, p in policies.items()},
        "against_prior": difference(policies["selected"], original["incumbent"]),
    }


def reconstruct(root, stage, inputs, **kwargs):
    lock, previous, layouts, selected, tested = inputs
    book = runner.Ledger(root, stage, lock["plan"], previous, **kwargs)
    data = search(lock, book) if stage == "search" else assess(lock, selected, tested, book)
    require(layouts == book.layouts, "identical physical layouts")
    return book, data


def verify_stage(root, stage, history=True, primary=None):
    inputs = d.dependencies(stage, history=history)
    ledger, data = reconstruct(root, stage, inputs)
    receipt = ledger.finish(data)
    path = d.RECEIPTS[stage]
    require(logs.read(path) == receipt, "reconstructed estimator receipt")
    if history:
        d.before(d.LOCK if stage == "search" else main.RECEIPTS["assessment"], path)
    if primary is not None:
        if stage == "search":
            stages = {k: logs.read(main.RECEIPTS[k]) for k in ("refine", "search")}
            require(d.missing(primary, stages) == inputs[0]["cases"], "all development misses")
        else:
            for scene in inputs[0]["plan"]["assessment"]:
                require(
                    measure.reset(root / stage, scene) == measure.reset(primary / stage, scene),
                    "original test frame",
                )
    return receipt


def collect(stage, workers):
    path = d.RECEIPTS[stage]
    inputs = d.dependencies(stage, runtime=True)
    require(1 <= workers <= inputs[0]["max_workers"] and not path.exists(), "new stage")
    folder = d.ROOT / stage
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(d.ROOT):
        require(not path.exists(), "unsealed")
        if stage == "search":
            d.unopened()
            for s, case in inputs[0]["cases"].items():
                copy_starts([s], main.ROOT / case["stage"] / "starts", folder / "starts")
        else:
            copy_starts(
                inputs[0]["plan"]["assessment"], main.ROOT / stage / "starts", folder / "starts"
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
        require(inputs == d.dependencies(stage, runtime=True), "unchanged inputs")
        again, replayed = reconstruct(d.ROOT, stage, inputs)
        require(result == again.finish(replayed), "second pass")
        logs.write(path, result)
        print(
            f"Aperture {stage} sealed · {result['executions']} executions · {result['commands']} commands"
        )
