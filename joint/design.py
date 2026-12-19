"""Lock the controller language, randomization, information flow and test sets."""

from dataclasses import asdict

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from guard import common
from rewind import design as old
from search import logs
from study import register

from . import evolution as ev
from . import ideas, policy, stats
from .policy import HERE, PROJECT, require

ID = "peg-joint-v1"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
STAGES = ("propose", "search", "refine", "assessment")
RECEIPTS = {k: HERE / f"{k}.json" for k in STAGES}
SEARCH_SEED = 2026121910
SCENE_SEED = 2026121911
ORDER_SEED = 2026121912
GROUPS = 10
SCREEN = 16
VALIDATE = 32
TUNE = 32
CONFIRM = 64
TEST = 512
OVERLAP = 128
CALLS = {
    "propose": GROUPS * len(ideas.FOCI),
    "search": 0,
    "refine": len(ideas.REFINE),
    "assessment": 0,
}


def blocked():
    used, layouts = old.blocked()
    previous = logs.read(old.LOCK)["plan"]
    for panel in [*previous["screen"].values(), previous["assessment"]]:
        used.update(panel)
    for path in (old.SCREEN, old.FINAL):
        layouts.update(logs.read(path)["layouts"].values())
    return used, layouts


def schedule():
    used, layouts = blocked()
    n = GROUPS * (SCREEN + VALIDATE) + TUNE + CONFIRM + TEST
    seeds = common.draw(SCENE_SEED, n, used)
    require(used.isdisjoint(seeds) and len(set(seeds)) == n, "fresh independent layouts")
    stream = iter(seeds)

    def take(n):
        return [next(stream) for _ in range(n)]

    groups = [
        {"seed": SEARCH_SEED + i, "screen": take(SCREEN), "validate": take(VALIDATE)}
        for i in range(GROUPS)
    ]
    return {
        "scene_seed": SCENE_SEED,
        "order_seed": ORDER_SEED,
        "excluded_seeds": logs.digest(sorted(used)),
        "excluded_layouts": logs.digest(sorted(layouts)),
        "groups": groups,
        "tune": take(TUNE),
        "confirm": take(CONFIRM),
        "assessment": take(TEST),
        "overlap": OVERLAP,
        "methods": list(ev.METHODS),
        "slots": ev.SLOTS,
        "finalists": ev.FINALISTS,
        "tune_slots": 1 + GROUPS + 6 * len(ideas.REFINE) + ev.POLISH,
        "confirm_slots": 10,
        "bootstrap": {"seed": stats.BOOT_SEED, "draws": stats.DRAWS},
        "start": asdict(policy.START),
        "incumbent": asdict(policy.INCUMBENT),
        "bounds": {k: list(v) for k, v in policy.BOUNDS.items()},
        "references": {k: sandbox.identifier(source) for k, source in policy.references().items()},
        "prompt_digests": [logs.digest(ideas.request(i)) for i in range(len(ideas.FOCI))],
    }


def panels(plan, stage):
    if stage == "search":
        return {s: p for g in plan["groups"] for p in ("screen", "validate") for s in g[p]}
    if stage == "refine":
        return {s: p for p in ("tune", "confirm") for s in plan[p]}
    if stage == "assessment":
        return dict.fromkeys(plan["assessment"], "test")
    require(stage == "propose", "panel stage")
    return {}


def registration(revision, date, hardware):
    names = (
        "PLAN.md",
        "__init__.py",
        "__main__.py",
        "design.py",
        "ideas.py",
        "policy.py",
        "evolution.py",
        "experiment.py",
        "runner.py",
        "measure.py",
        "stats.py",
    )
    paths = [HERE / name for name in names]
    paths.extend([old.LOCK, old.SCREEN, old.SELECTION, old.FINAL, policy.PAST])
    paths.append(old.program_path(logs.read(old.LOCK)["plan"]["parents"][7]))
    paths.extend(
        PROJECT / name
        for name in (
            "tests/test_joint.py",
            "pyproject.toml",
            "benchmarks/peg_reobserve.py",
            "experiments/records.py",
            "experiments/selection.py",
            "experiments/results/peg-forward-runs.csv",
            "benchmarks/repair/unrestricted.json",
            "guard/common.py",
            "report/approach.py",
            "study/register.py",
            "rewind/design.py",
            "rewind/motion.py",
            "rewind/engine.py",
            "rewind/deploy.py",
            "wrist/advance_signal.py",
            "wrist/tip_motion.py",
        )
    )
    return {
        "id": ID,
        "code_revision": revision,
        "date_utc": date,
        "hardware": hardware,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in sorted(paths)},
        "evaluator_and_search": logs.code_hash(),
        "task": sim.PEG,
        "limit": sim.HORIZONS[sim.PEG],
        "live_requests": CALLS,
        "max_workers": 6,
        "plan": schedule(),
    }


def freeze():
    require(not any(p.exists() for p in (LOCK, ROOT, *RECEIPTS.values())), "new experiment")
    require(not register.git("status", "--porcelain"), "clean revision")
    revision = register.git("rev-parse", "HEAD").decode().strip()
    lock = registration(revision, records.now(), register.machine())
    register.git("ls-files", "--error-unmatch", "--", *lock["inputs"])
    logs.write(LOCK, lock)


def verify(runtime=False, history=True):
    lock = logs.read(LOCK)
    revision = lock["code_revision"]
    require(lock == registration(revision, lock["date_utc"], lock["hardware"]), "registration")
    if runtime:
        require(lock["hardware"] == register.machine(), "environment")
    if history:
        commit = register.publication(LOCK)
        require(
            register.git("rev-parse", commit + "^").decode().strip() == revision, "freeze parent"
        )
        require(
            not register.git("diff", "--name-only", revision, "HEAD", "--", *lock["inputs"]),
            "committed inputs",
        )
    return lock
