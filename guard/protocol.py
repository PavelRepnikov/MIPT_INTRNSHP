"""Register the program population, independent schedules, endpoints and budgets."""

import json
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from recovery import protocol as previous
from recovery.protocol import require
from search import evaluation, logs, model
from study import design, register

from . import census, common, planning, requests
from .case import design as case

ID = "peg-guard-v1"
ROOT = common.PROJECT / "runs" / ID
HERE = Path(__file__).resolve().parent
LOCK = HERE / "registration.json"
STAGES = ("survey", "parents", "repairs", "test")
RECEIPTS = tuple(HERE / f"{s}.json" for s in ("panels", "pairs", "deployment", "assessment"))
REHEARSAL = "peg-guard-demo"
FIXTURES = (2142679768, 580635847, 670259614, 186872034, 2077207346, 1019570689, 55510199)
FIXTURE_TEST = (
    2146374318,
    470075391,
    464496781,
    106578311,
    1596981930,
    360644743,
    2015014757,
    537897117,
)
FIXTURE_WIN = 1598200673


def receipt(stage):
    return RECEIPTS[STAGES.index(stage)]


def historical():
    inputs = json.loads((common.PROJECT / "quartet/overlap.json").read_bytes())["panels"]
    used = {int(s): l for panel in inputs.values() for s, l in panel.items()}
    for record in logs.read(previous.receipt("survey"))["data"]["measurements"]:
        used[record["seed"]] = record["layout"]
    for path in (
        previous.receipt("test"),
        common.phases.RECEIPTS[1],
        common.transfer.RECEIPTS[1],
        common.fixed.ASSESSMENT,
    ):
        row = logs.read(path)["data"]
        used.update(zip(row["scenes"], row["layouts"], strict=True))
    require(set(used.values()) == common.previous_layouts(), "earlier layout map")
    return used


def schedule(table, *, demo=False):
    if demo:
        wins = [FIXTURE_WIN]
        fresh = list(FIXTURES)
        test = list(FIXTURE_TEST)
    else:
        wins = [r["win"]["scene"] for r in table["parents"]]
        blocked = common.previous_seeds()
        require(set(wins) <= blocked, "historical seed membership")
        blocked.update(case.schedule()["scenes"])
        fresh = common.draw(planning.SEEDS["survey"], planning.SURVEY, blocked)
        test = common.draw(planning.SEEDS["assessment"], planning.RESERVE, blocked.union(fresh))
    unique = sorted(set(wins))
    layouts = historical()
    require(len({layouts[x] for x in unique}) == len(unique), "historical controls")
    return {
        "demo": demo,
        "seeds": planning.SEEDS,
        "nominees": wins,
        "controls": {str(x): layouts[x] for x in unique},
        "survey": fresh,
        "test": test,
        "drafts": len(wins),
        "rounds": planning.ROUNDS,
        "max_parents": 1 if demo else planning.LIMIT,
    }


def parents(demo):
    if demo:
        return {1: common.fixed.source_path("parent").read_bytes()}
    return census.sources(logs.read(census.INDEX))


def registration(head, date):
    table = census.catalogue()
    require(table == logs.read(census.INDEX), "historical winner census")
    census.sources(table)
    files = [
        *census.tables(),
        *(
            "guard/" + name
            for name in (
                "CENSUS.md",
                "census.py",
                "catalogue.json",
                "parents.json.xz",
                "case/registration.json",
                "case/design.py",
                "__main__.py",
                "protocol.py",
                "scoring.py",
                "planning.py",
                "requests.py",
                "survey.py",
                "collect.py",
                "metrics.py",
            )
        ),
        "tests/test_guard_census.py",
        "tests/test_guard_planning.py",
        "tests/test_guard_collect.py",
        "tests/test_guard_metrics.py",
    ]
    return {
        "id": ID,
        "schema": 1,
        "code_revision": head,
        "date_utc": date,
        "inputs": common.inputs(files),
        "base_registration": logs.digest(logs.read(previous.LOCK)),
        "plan": schedule(table),
        "workers": 8,
        "horizon": sim.HORIZONS[sim.PEG],
        "model": model.MODEL,
        "thinking": "disabled",
        "temperature": 0.5,
        "max_tokens": design.MAX_TOKENS,
        "max_body_bytes": design.MAX_BYTES,
        "action_timeout_s": evaluation.TIMEOUT,
        "worker_limits": sandbox.LIMITS,
        "scope": requests.SCOPE,
        "arms": list(planning.ARMS),
        "rules": list(planning.RULES),
        "labels": list(planning.LABELS),
        "challenge": planning.CHALLENGE,
        "max_calls": planning.budget(planning.LIMIT)["calls"],
        "assessment_cap": planning.POSITIONS,
        "primary": "Focused minus Open deployed success in percentage points",
        "useful_pp": 0.50,
        "alpha": 0.05,
        "bootstrap": 10000,
    }


def freeze():
    register.publication(case.LOCK)
    common.freeze(LOCK, ROOT, RECEIPTS, registration)


def identity(*, demo=False, runtime=False):
    if demo:
        return {
            "id": REHEARSAL,
            "registration": None,
            "commit": None,
            "simulators": {sim.PEG: register.simulators()[sim.PEG]},
            "plan": schedule(None, demo=True),
        }
    identity = common.identity(LOCK, registration, runtime)
    return {**identity, "plan": logs.read(LOCK)["plan"]}


def prior_case():
    # The only experimental information from the fixed case used by collection
    # is the predeclared sequence and the physical fingerprints for exclusion.
    order = register.publication(case.ASSESSMENT)
    register.git("merge-base", "--is-ancestor", register.publication(LOCK), order + "^")
    panel = logs.read(case.ASSESSMENT)["data"]
    require(
        panel["scenes"] == case.schedule()["scenes"] and len(panel["layouts"]) == case.N,
        "fixed assignment",
    )
    known = {x for x in panel["layouts"] if x}
    require(len(known) == sum(x is not None for x in panel["layouts"]), "unique fixed panel")
    return order, known
