"""Lock the pickup experiment after the timing test, before drawing any outcomes."""

from evaluator import sandbox
from experiments import records
from guard import common
from search import logs
from study import register

from .. import design as main
from ..pace import design as pace
from ..pace import run as timing
from ..policy import PROJECT, require
from ..route import design as route
from . import search

ID = "peg-joint-grip-v1"
ROOT = PROJECT / "runs" / ID
HERE = main.HERE / "grip"
LOCK = HERE / "registration.json"
STAGES = ("search", "assessment")
RECEIPTS = {"search": HERE / "selection.json", "assessment": HERE / "assessment.json"}
REHEARSAL = HERE / "rehearsal.json"
SEED = 2026122050
ORDER = 2026122051
MUTATE = 2026122052
MINE = 1024
FIT = 768
VALIDATE = 512
TEST = 2048


def bases():
    selected = logs.read(pace.RECEIPTS["search"])["data"]
    programs = timing.programs(pace.bases(), selected["choice"])
    require(selected["preferred"] == "learned", "previous choice")
    for k in ("prior", "learned"):
        require(sandbox.identifier(programs[k]) == selected["programs"][k], "previous program")
    return {"parent": programs["learned"], "prior": programs["prior"]}


def panels():
    used, _ = main.blocked()
    for study in (main, route, pace):
        plan = logs.read(study.LOCK)["plan"]
        for stage in study.STAGES:
            used.update(main.panels(plan, stage))
    rehearsal = logs.read(REHEARSAL)
    used.update(map(int, rehearsal["layouts"]))
    used.update((20, 37))
    n = MINE + FIT + VALIDATE + TEST
    fresh = common.draw(SEED, n, used)
    require(used.isdisjoint(fresh) and len(set(fresh)) == n, "disjoint pickup panel")
    return {
        "groups": [
            {"screen": fresh[:MINE], "validate": fresh[MINE + FIT : -TEST]},
            {"screen": fresh[MINE : MINE + FIT], "validate": []},
        ],
        "assessment": fresh[-TEST:],
        "scene_seed": SEED,
        "order_seed": ORDER,
        "mutation_seed": MUTATE,
        "excluded_seeds": logs.digest(sorted(used)),
        "pairs": search.PAIRS,
        "slots": search.SLOTS,
        "random_draws": search.DRAWS,
    }


def registration(prior, head, date):
    files = [
        HERE / name
        for name in (
            "PLAN.md",
            "__init__.py",
            "__main__.py",
            "controller.py",
            "design.py",
            "search.py",
            "run.py",
            "rehearsal.json",
        )
    ]
    files.append(PROJECT / "tests/test_joint_grip.py")
    return {
        "id": ID,
        "code_revision": head,
        "date_utc": date,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in sorted(files)},
        "timing_assessment": logs.digest(prior),
        "programs": {k: sandbox.identifier(p) for k, p in bases().items()},
        "plan": panels(),
        "max_workers": logs.read(pace.LOCK)["max_workers"],
        "live_requests": 0,
    }


def previous(*, history=True, runtime=False):
    _, parent, used, _ = pace.dependencies("assessment", history=history, runtime=runtime)
    tested = logs.read(pace.RECEIPTS["assessment"])
    require(tested["previous"] == parent, "timing assessment")
    if history:
        route.before(pace.RECEIPTS["search"], pace.RECEIPTS["assessment"])
    used.update(tested["layouts"].values())
    used.update(logs.read(REHEARSAL)["layouts"].values())
    return tested, used


def freeze():
    require(not any(p.exists() for p in (LOCK, ROOT, *RECEIPTS.values())), "new pickup study")
    require(not register.git("status", "--porcelain"), "clean revision")
    head = register.git("rev-parse", "HEAD").decode().strip()
    lock = registration(previous(runtime=True)[0], head, records.now())
    register.git("ls-files", "--error-unmatch", "--", *lock["inputs"])
    logs.write(LOCK, lock)


def verify(*, history=True, runtime=False):
    tested, used = previous(history=history, runtime=runtime)
    lock = logs.read(LOCK)
    head = lock["code_revision"]
    require(lock == registration(tested, head, lock["date_utc"]), "locked pickup study")
    if history:
        route.before(pace.RECEIPTS["assessment"], LOCK)
        require(
            register.git("rev-parse", register.publication(LOCK) + "^").decode().strip() == head
            and not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"]),
            "unchanged pickup inputs",
        )
    return lock, used


def dependencies(stage, *, history=True, runtime=False):
    require(stage in STAGES, "pickup stage")
    lock, used = verify(history=history, runtime=runtime)
    if stage == "search":
        return lock, logs.digest(lock), used, None
    selected = logs.read(RECEIPTS["search"])
    require(
        selected["previous"] == logs.digest(lock) and selected["stage"] == "search", "selection"
    )
    if history:
        route.before(LOCK, RECEIPTS["search"])
    used.update(selected["layouts"].values())
    return lock, logs.digest(selected), used, selected
