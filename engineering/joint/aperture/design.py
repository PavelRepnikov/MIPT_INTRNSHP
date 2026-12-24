"""Lock both motor programs and the complete split before learning a missing-target repair."""

import random
from collections import Counter

from evaluator import protocol, sandbox
from experiments import records
from search import logs
from study import register

from .. import design as main
from .. import measure, runner
from ..policy import PROJECT, Recipe, controller, incumbent, require
from ..route.design import before
from . import fit

ID = "peg-joint-aperture-v1"
ROOT = PROJECT / "runs" / ID
HERE = main.HERE / "aperture"
LOCK = HERE / "registration.json"
STAGES = ("search", "assessment")
RECEIPTS = {"search": HERE / "selection.json", "assessment": HERE / "assessment.json"}
SEED = 2026122030
SPLIT = 16
INITIAL = 12
SLOTS = 24
FINALISTS = 6


def bases(lock):
    programs = {"selected": controller(Recipe(**lock["challenger"])), "incumbent": incumbent()}
    require({k: sandbox.identifier(p) for k, p in programs.items()} == lock["bases"], "parents")
    return programs


def missing(primary, stages):
    """Filter the entire development panel without reading simulator states or results."""
    output = {}
    for stage in ("search", "refine"):
        folder = primary / stage
        for scene in sorted(stages[stage]["layouts"], key=int):
            raw = (folder / "starts" / f"{scene}.bin").read_bytes()
            if fit.eligible(protocol.decode(raw[96:], False)):
                output[scene] = {"stage": stage, "reset": list(measure.reset(folder, int(scene)))}
    return output


def registration(inputs, cases, revision, date):
    base, parent, stages = inputs
    require(Counter(c["stage"] for c in cases.values()) == {"search": 35, "refine": 6}, "panel")
    for s, case in cases.items():
        require(s in stages[case["stage"]]["layouts"], "development start")
    seeds = sorted(map(int, cases))
    random.Random(SEED).shuffle(seeds)
    selection = stages["refine"]["data"]["choice"]
    paths = [
        HERE / name
        for name in ("PLAN.md", "__init__.py", "__main__.py", "design.py", "fit.py", "run.py")
    ]
    paths.extend([HERE.parent / "route" / name for name in ("run.py", "design.py")])
    paths.extend(PROJECT / "tests" / p for p in ("test_joint_aperture.py", "test_peg_square.py"))
    result = {
        "id": ID,
        "refinement": parent,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in paths},
        "code_revision": revision,
        "date_utc": date,
        "cases": cases,
        "plan": {
            "split_seed": SEED,
            "order_seed": SEED + 1,
            "mutation_seed": SEED + 2,
            "groups": [{"screen": seeds[:SPLIT], "validate": seeds[SPLIT:]}],
            "assessment": base["plan"]["assessment"],
            "initial": INITIAL,
            "slots": SLOTS,
            "finalists": FINALISTS,
        },
        "bases": {
            "selected": selection["policy"],
            "incumbent": base["plan"]["references"]["incumbent"],
        },
        "challenger": selection["recipe"],
        "max_workers": base["max_workers"],
        "live_requests": 0,
    }
    bases(result)
    return result


def unopened():
    require(
        not (main.ROOT / "assessment").exists() and not main.RECEIPTS["assessment"].exists(),
        "decide before primary test",
    )


def freeze():
    unopened()
    require(not any(p.exists() for p in [LOCK, ROOT, *RECEIPTS.values()]), "new study")
    require(not register.git("status", "--porcelain"), "clean revision")
    head = register.git("rev-parse", "HEAD").decode().strip()
    inputs = runner.dependencies("assessment", runtime=True)
    data = registration(inputs, missing(main.ROOT, inputs[2]), head, records.now())
    register.git("ls-files", "--error-unmatch", "--", *data["inputs"])
    logs.write(LOCK, data)


def dependencies(stage, *, history=True, runtime=False):
    require(stage in STAGES, "aperture stage")
    inputs = runner.dependencies("assessment", history=history, runtime=runtime)
    data = logs.read(LOCK)
    head = data["code_revision"]
    require(data == registration(inputs, data["cases"], head, data["date_utc"]), "locked design")
    if history:
        before(main.RECEIPTS["refine"], LOCK)
        require(
            register.git("rev-parse", register.publication(LOCK) + "^").decode().strip() == head
            and not register.git("diff", "--name-only", head, "HEAD", "--", *data["inputs"]),
            "aperture history",
        )
    if stage == "search":
        layouts = {s: inputs[2][v["stage"]]["layouts"][s] for s, v in data["cases"].items()}
        return data, logs.digest(data), layouts, None, None
    selected = logs.read(RECEIPTS["search"])
    require(selected["previous"] == logs.digest(data) and selected["stage"] == "search", "fit")
    tested = logs.read(main.RECEIPTS["assessment"])
    require(tested["previous"] == data["refinement"] and tested["stage"] == "assessment", "test")
    if history:
        before(LOCK, RECEIPTS["search"])
        before(RECEIPTS["search"], main.RECEIPTS["assessment"])
    digest = logs.digest([logs.digest(selected), logs.digest(tested)])
    return data, digest, tested["layouts"], selected, tested
