"""Independent calibration and a precommitted comparison on the original test panel."""

from evaluator import sandbox
from experiments import records
from guard import common
from search import logs
from study import register

from .. import design as main
from .. import runner
from ..policy import PROJECT, Recipe, controller, require

ID = "peg-joint-route-v1"
ROOT = PROJECT / "runs" / ID
HERE = main.HERE / "route"
LOCK = HERE / "registration.json"
STAGES = ("search", "assessment")
RECEIPTS = {"search": HERE / "selection.json", "assessment": HERE / "assessment.json"}
SCENE_SEED = 2026121921
ORDER_SEED = 2026121922
SIZE = 256


def panels(plan):
    used, _ = main.blocked()
    for stage in main.STAGES:
        used.update(main.panels(plan, stage))
    fresh = common.draw(SCENE_SEED, SIZE, used)
    require(used.isdisjoint(fresh) and len(set(fresh)) == SIZE, "additional calibration panel")
    return {
        "groups": [{"screen": fresh, "validate": []}],
        "assessment": plan["assessment"],
        "scene_seed": SCENE_SEED,
        "order_seed": ORDER_SEED,
    }


def library(confirmed):
    entries = []
    for i, row in enumerate(confirmed):
        source = controller(Recipe(**row["recipe"]))
        require(sandbox.identifier(source) == row["policy"], "confirmed source")
        entries.append(
            {"index": i, "slot": row["slot"], "policy": row["policy"], "recipe": row["recipe"]}
        )
    require(len(entries) == len({r["policy"] for r in entries}) == 10, "ten distinct programs")
    return entries


def registration(inputs, head, date):
    lock, previous, receipts = inputs
    files = [
        HERE / k
        for k in (
            "PLAN.md",
            "__main__.py",
            "__init__.py",
            "geometry.py",
            "tree.py",
            "design.py",
            "run.py",
        )
    ]
    files.append(PROJECT / "tests/test_joint_route.py")
    return {
        "id": ID,
        "code_revision": head,
        "date_utc": date,
        "refinement": previous,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in sorted(files)},
        "plan": panels(lock["plan"]),
        "library": library(receipts["refine"]["data"]["confirm"]),
        "max_workers": lock["max_workers"],
        "live_requests": 0,
    }


def freeze():
    require(
        not any(
            p.exists()
            for p in (
                LOCK,
                ROOT,
                *RECEIPTS.values(),
                main.RECEIPTS["assessment"],
                main.ROOT / "assessment",
            )
        ),
        "register before either assessment",
    )
    require(not register.git("status", "--porcelain"), "clean revision")
    head = register.git("rev-parse", "HEAD").decode().strip()
    inputs = runner.dependencies("assessment", runtime=True)
    data = registration(inputs, head, records.now())
    register.git("ls-files", "--error-unmatch", "--", *data["inputs"])
    logs.write(LOCK, data)


def before(first, last):
    register.git(
        "merge-base", "--is-ancestor", register.publication(first), register.publication(last) + "^"
    )


def dependencies(stage, *, history=True, runtime=False):
    require(stage in STAGES, "routing stage")
    inputs = runner.dependencies("assessment", history=history, runtime=runtime)
    data = logs.read(LOCK)
    head = data["code_revision"]
    require(data == registration(inputs, head, data["date_utc"]), "routing registration")
    if history:
        before(main.RECEIPTS["refine"], LOCK)
        require(
            register.git("rev-parse", register.publication(LOCK) + "^").decode().strip() == head,
            "registration parent",
        )
        require(
            not register.git("diff", "--name-only", head, "HEAD", "--", *data["inputs"]),
            "committed routing inputs",
        )
    previous = logs.digest(data)
    used = main.blocked()[1]
    for r in inputs[2].values():
        used.update(r["layouts"].values())
    if stage == "search":
        return data, previous, used, None, None
    selected = logs.read(RECEIPTS["search"])
    require(selected["previous"] == previous and selected["stage"] == "search", "fitted strategy")
    tested = logs.read(main.RECEIPTS["assessment"])
    require(
        tested["previous"] == data["refinement"] and tested["stage"] == "assessment", "shared test"
    )
    if history:
        before(LOCK, RECEIPTS["search"])
        before(RECEIPTS["search"], main.RECEIPTS["assessment"])
    used.update(selected["layouts"].values())
    return data, logs.digest([logs.digest(selected), logs.digest(tested)]), used, selected, tested
