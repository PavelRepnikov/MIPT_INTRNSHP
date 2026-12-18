"""Freeze the three fixed sources and a new unfiltered panel before collection."""

import random
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from recovery.confirmation import design as old
from recovery.protocol import require
from search import program

from .. import branch, common

ID = "peg-guard-case-v1"
HERE = Path(__file__).resolve().parent
ROOT = common.PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
ASSESSMENT = HERE / "assessment.json"
STAGES = ("test",)
RECEIPTS = (ASSESSMENT,)
SLOT = 170
N = 8192
ROLES = ("parent", "open", "guard")
SEEDS = {"layouts": 2026121821, "order": 2026121822}


def schedule():
    order = list(ROLES)
    random.Random(SEEDS["order"]).shuffle(order)
    return {
        "seeds": SEEDS,
        "order": order,
        "scenes": common.draw(SEEDS["layouts"], N, common.previous_seeds()),
    }


def policies():
    sources = old.policies()
    parent = sources["parent"]
    edited = program.validate(program.definitions(sources["subset"]).decode())
    require(edited.source == sources["subset"], "original perception change")
    part = branch.definition(edited).decode()
    require(branch.proposal(parent, part).source == edited.source, "same intervention")
    wrapped = branch.restrict(parent, edited)
    return {"parent": parent, "open": edited.source, "guard": wrapped}


def registration(head, date):
    files = [
        "guard/scoring.py",
        "tests/test_guard_case.py",
        *("guard/case/" + file for file in ("__init__.py", "__main__.py", "design.py", "run.py")),
    ]
    return {
        "id": ID,
        "schema": 1,
        "date_utc": date,
        "code_revision": head,
        "inputs": common.inputs(files),
        "policies": {k: sandbox.identifier(v) for k, v in policies().items()},
        "slot": SLOT,
        "schedule": schedule(),
        "roles": list(ROLES),
        "workers": 8,
        "positions": N * len(ROLES),
        "horizon": sim.HORIZONS[sim.PEG],
        "calls": 0,
        "primary": "skill_preserving_recovery",
    }


def freeze():
    common.freeze(LOCK, ROOT, RECEIPTS, registration)


def identity(runtime=False):
    return common.identity(LOCK, registration, runtime)
