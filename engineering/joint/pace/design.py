"""Register a new timing search and an independent 1,024-layout test."""

from evaluator import sandbox
from experiments import records
from guard import common
from search import logs
from study import register

from .. import design as main
from .. import runner
from ..aperture import design as aperture
from ..aperture import fit
from ..policy import PROJECT, require
from ..route import design as route
from . import controller, search

ID = "peg-joint-pace-v1"
ROOT = PROJECT / "runs" / ID
HERE = main.HERE / "pace"
LOCK = HERE / "registration.json"
STAGES = ("search", "assessment")
RECEIPTS = {"search": HERE / "selection.json", "assessment": HERE / "assessment.json"}
SCENE_SEED = 2026122040
ORDER_SEED = 2026122041
MUTATE_SEED = 2026122042
VALIDATE = 192
TEST = 1024
BASES = ("parent", "wait", "feedback", "challenger", "prior", "repaired_prior")


def bases():
    original = aperture.bases(logs.read(aperture.LOCK))
    repair = logs.read(aperture.RECEIPTS["search"])["data"]
    chosen = fit.Fit(**repair["choice"]["fit"])
    patched = {k: fit.compile_policy(v, chosen) for k, v in original.items()}
    require(
        {k: sandbox.identifier(p) for k, p in patched.items()} == repair["patched"],
        "previous choices",
    )
    parent = patched["selected"]
    return {
        "parent": parent,
        "wait": controller.compile_policy(parent, controller.WAIT),
        "feedback": controller.compile_policy(parent, controller.FEEDBACK),
        "challenger": original["selected"],
        "prior": original["incumbent"],
        "repaired_prior": patched["incumbent"],
    }


def pairs(scenes, features, scores):
    """Match each visible-target miss to one unused insertion by peg dimensions."""
    cases = list(zip(scenes, features, scores, strict=True))
    wins = [(s, f) for s, f, y in cases if f[0] and y == "W"]
    result = []
    for s, x, outcome in cases:
        if not x[0] or outcome != "-":
            continue

        def distance(pair, a=x):
            b = pair[1]
            return (a[0] - b[0]) ** 2 + 9 * (a[1] - b[1]) ** 2

        require(wins, "unused matched success")
        found = min(wins, key=distance)
        wins.remove(found)
        result.extend((s, found[0]))
    return result


def panels(primary, library, training, challenger):
    measured = training["data"]
    calibration = library["plan"]["groups"][0]["screen"]
    (score,) = [p for p in measured["programs"] if p["policy"] == challenger]
    screen = pairs(calibration, measured["features"], score["outcomes"])
    require(len(screen) == len(set(screen)) == 48, "development replay pairs")
    used, _ = main.blocked()
    used.update(calibration)
    for stage in main.STAGES:
        used.update(main.panels(primary["plan"], stage))
    fresh = common.draw(SCENE_SEED, VALIDATE + TEST, used)
    require(used.isdisjoint(fresh) and len(set(fresh)) == VALIDATE + TEST, "fresh starts")
    return {
        "groups": [{"screen": screen, "validate": fresh[:VALIDATE]}],
        "assessment": fresh[VALIDATE:],
        "scene_seed": SCENE_SEED,
        "excluded_seeds": logs.digest(sorted(used)),
        "order_seed": ORDER_SEED,
        "mutation_seed": MUTATE_SEED,
        "slots": search.SLOTS,
        "random_draws": search.RANDOM,
        "finalists": search.FINALISTS,
    }


def registration(primary, head, date):
    programs = {k: sandbox.identifier(p) for k, p in bases().items()}
    training = logs.read(route.RECEIPTS["search"])
    library = logs.read(route.LOCK)
    repair = logs.read(aperture.RECEIPTS["search"])
    require(
        training["previous"] == logs.digest(library)
        and repair["previous"] == logs.digest(logs.read(aperture.LOCK)),
        "precursor studies",
    )
    files = [
        HERE / name
        for name in (
            "PLAN.md",
            "__main__.py",
            "__init__.py",
            "controller.py",
            "design.py",
            "run.py",
            "search.py",
        )
    ]
    files.extend([PROJECT / "tests/test_joint_pace.py", route.HERE / "run.py"])
    return {
        "id": ID,
        "code_revision": head,
        "date_utc": date,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in sorted(files)},
        "calibration": logs.digest(training),
        "repair": logs.digest(repair),
        "plan": panels(primary, library, training, programs["challenger"]),
        "programs": programs,
        "max_workers": primary["max_workers"],
        "live_requests": 0,
    }


def previous(*, history=True, runtime=False):
    for study in (route, aperture):
        study.dependencies("search", history=history, runtime=runtime)
        if history:
            route.before(study.LOCK, study.RECEIPTS["search"])
    return runner.dependencies("assessment", history=history, runtime=runtime)


def freeze():
    require(not any(p.exists() for p in (LOCK, ROOT, *RECEIPTS.values())), "new timing study")
    require(not register.git("status", "--porcelain"), "clean revision")
    head = register.git("rev-parse", "HEAD").decode().strip()
    lock = registration(previous(runtime=True)[0], head, records.now())
    register.git("ls-files", "--error-unmatch", "--", *lock["inputs"])
    logs.write(LOCK, lock)


def verify(*, history=True, runtime=False):
    primary = previous(history=history, runtime=runtime)
    lock = logs.read(LOCK)
    head = lock["code_revision"]
    require(lock == registration(primary[0], head, lock["date_utc"]), "locked timing study")
    if history:
        for study in (route, aperture):
            route.before(study.RECEIPTS["search"], LOCK)
        require(
            register.git("rev-parse", register.publication(LOCK) + "^").decode().strip() == head
            and not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"]),
            "unchanged timing inputs",
        )
    return lock, primary


def dependencies(stage, *, history=True, runtime=False):
    require(stage in STAGES, "timing stage")
    lock, (_, prior, stages) = verify(history=history, runtime=runtime)
    # This study starts after the primary test. Only its physical layout IDs
    # are used to reject duplicate starts, never a score or action.
    original = logs.read(main.RECEIPTS["assessment"])
    require(original["previous"] == prior, "primary assessment")
    if history:
        register.publication(main.RECEIPTS["assessment"])
    previous_digest = logs.digest([logs.digest(lock), logs.digest(original)])
    calibration = logs.read(route.RECEIPTS["search"])
    screen = lock["plan"]["groups"][0]["screen"]
    used = main.blocked()[1]
    for r in [*stages.values(), original]:
        used.update(r["layouts"].values())
    require(used.isdisjoint(calibration["layouts"].values()), "disjoint calibration layouts")
    used.update(layout for s, layout in calibration["layouts"].items() if int(s) not in screen)
    if stage == "search":
        return lock, previous_digest, used, None
    selected = logs.read(RECEIPTS["search"])
    require(selected["previous"] == previous_digest and selected["stage"] == "search", "selection")
    if history:
        route.before(LOCK, RECEIPTS["search"])
    used.update(selected["layouts"].values())
    return lock, logs.digest(selected), used, selected
