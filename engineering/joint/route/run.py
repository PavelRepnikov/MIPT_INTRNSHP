"""Learn on a separate panel. Issue one camera-based decision at reset on each test layout."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby

from evaluator import sandbox
from experiments import records
from search import logs

from .. import design as main
from .. import experiment, measure, runner, stats
from ..policy import Recipe, controller, require
from . import design as d
from . import geometry, tree


def programs(lock):
    return [controller(Recipe(**row["recipe"])) for row in lock["library"]]


def source(lock, selection):
    recipes = [row["recipe"] for row in lock["library"]]
    return geometry.deploy(selection["tree"], recipes)


def search(lock, ledger):
    scenes = lock["plan"]["groups"][0]["screen"]
    choices = programs(lock)
    scored = ledger.batch("screen", scenes, dict(enumerate(choices)))
    x = [geometry.frame(ledger.folder, s) for s in scenes]
    y = []
    for i in range(len(scenes)):
        rows = [scored[j][i] for j in range(len(choices))]
        y.append([[r["win"], r["error"], r["steps"] if r["win"] else 0] for r in rows])
    selection = tree.learn(x, y)
    return {
        "selection": selection,
        "features": x,
        "programs": [experiment.score(p, scored[i], detail=True) for i, p in enumerate(choices)],
        "adaptive": sandbox.identifier(source(lock, selection)),
        "reference": sandbox.identifier(choices[selection["fixed"]]),
    }


def copy_starts(scenes, origin, folder):
    """Reuse the matched primary panel exactly. Never resample a test start."""
    folder.mkdir(parents=True, exist_ok=True)
    for s in scenes:
        path = folder / f"{s}.bin"
        raw = (origin / path.name).read_bytes()
        if path.exists():
            require(raw == path.read_bytes(), "shared reference frame")
        else:
            pending = path.with_suffix(".tmp")
            pending.write_bytes(raw)
            pending.replace(path)


def signature(packet):
    episode = packet["result"]["episode"]
    return logs.digest({k: v for k, v in episode.items() if k not in ("elapsed_s", "policy_s")})


def mechanics(folder, s, adaptive, which):
    def read(raw):
        path = measure.path(folder, s, sandbox.identifier(raw))
        return signature(logs.read(path))

    return read(adaptive) == read(which)


def assess(lock, selected, tested, ledger):
    scenes = lock["plan"]["assessment"]
    choice = selected["data"]["selection"]
    contestants = programs(lock)
    robot = source(lock, choice)
    fixed = contestants[choice["fixed"]]
    require(
        sandbox.identifier(robot) == selected["data"]["adaptive"]
        and sandbox.identifier(fixed) == selected["data"]["reference"],
        "locked programs",
    )
    x = [geometry.frame(ledger.folder, s) for s in scenes]
    indices = tree.choices(choice["tree"], x)
    available = {}
    pairs = sorted(zip(indices, scenes, strict=True))
    for leaf, group in groupby(pairs, key=lambda pair: pair[0]):
        panel = [s for _, s in group]
        scores = ledger.batch(
            "test", panel, {"adaptive": robot, "fixed": fixed, "direct": contestants[leaf]}
        )
        for i, s in enumerate(panel):
            matched = mechanics(ledger.folder, s, robot, contestants[leaf])
            available[s] = ({k: v[i] for k, v in scores.items()}, matched)
    require(ledger.layouts == tested["layouts"], "same held-out layouts")
    rows = [available[s][0] for s in scenes]
    adaptive = experiment.score(robot, [r["adaptive"] for r in rows], detail=True)
    reference = experiment.score(fixed, [r["fixed"] for r in rows], detail=True)
    leaf_scores = [r["direct"] for r in rows]
    alternatives = tested["data"]["policies"]
    controls = {
        "fixed": reference,
        "prior": alternatives["incumbent"],
        "challenger": alternatives["selected"],
    }
    return {
        "adaptive": adaptive,
        "fixed": reference,
        "comparisons": {
            k: stats.contrasts((stats.successes(adaptive) - stats.successes(v))[None, :])
            for k, v in controls.items()
        },
        "features": x,
        "routed": indices,
        "fixed_index": choice["fixed"],
        "direct_wins": sum(o["win"] for o in leaf_scores),
        "direct_errors": sum(o["error"] for o in leaf_scores),
        "mismatched": [s for s in scenes if not available[s][1]],
    }


def reconstruct(root, stage, inputs, *, pool=None, timer=None):
    lock, previous, excluded, selected, tested = inputs
    ledger = runner.Ledger(
        root, stage, lock["plan"], previous, history_layouts=excluded, pool=pool, timer=timer
    )
    if stage == "search":
        outcome = search(lock, ledger)
    else:
        outcome = assess(lock, selected, tested, ledger)
    return ledger, outcome


def verify_stage(root, stage, history=True, primary=None):
    inputs = d.dependencies(stage, history=history)
    ledger, data = reconstruct(root, stage, inputs)
    result = ledger.finish(data)
    path = d.RECEIPTS[stage]
    require(logs.read(path) == result, "reconstructed routing receipt")
    if history:
        d.before(d.LOCK if stage == "search" else main.RECEIPTS["assessment"], path)
    if primary is not None and stage == "assessment":
        for s in inputs[0]["plan"]["assessment"]:
            require(
                measure.reset(primary / stage, s) == measure.reset(root / stage, s),
                "matched public test",
            )
    return result


def collect(stage, workers):
    path = d.RECEIPTS[stage]
    inputs = d.dependencies(stage, runtime=True)
    require(
        1 <= workers <= inputs[0]["max_workers"] and not path.exists(), "worker count and new stage"
    )
    folder = d.ROOT / stage
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(d.ROOT):
        require(not path.exists(), "unsealed")
        if stage == "search":
            require(
                not (main.ROOT / "assessment").exists()
                and not main.RECEIPTS["assessment"].exists(),
                "fit before opening primary panel",
            )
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
            f"Routing {stage} sealed · {result['executions']} executions · {result['commands']} commands"
        )
