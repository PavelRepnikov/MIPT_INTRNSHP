"""Prospective registration and schedule for the paired four-search experiment."""

import random
from itertools import combinations
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, model
from study import design, register, rehearsal
from wrist import protocol as pilot

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "peg-quartets-v1"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
ALLOCATION = HERE / "allocation.json"
SELECTION = HERE / "selection.json"
PRIOR = "1ac87ba5fbc3ba62a3b17a2518a0a98e1a37522b"
ARMS = ("fresh", "wrist")
QUARTETS = 12
LAYOUT_SEED = 2026121701
ORDER_SEED = 2026121702
BOOT_SEED = 2026121703
PANELS = ("ranking", "refit", "routing", "uptake")


def excluded():
    used = pilot.excluded()
    for name in PANELS:
        for seeds in logs.read(PROJECT / "report" / name / "plan.json")["panels"].values():
            used.update(seeds)
    old = pilot.schedule()
    for seeds in old["panels"][sim.PEG].values():
        used.update(seeds)
    used.update(g["seed"] for g in old["groups"])
    used.update(old["probe_layouts"])
    used.update(logs.read(PROJECT / "wrist/deployment/plan.json")["scenes"])
    return used


def balanced_orders():
    """Each position in a quartet is W-first six times. No response determines order."""
    rng = random.Random(ORDER_SEED)
    for _ in range(QUARTETS // 6):
        patterns = list(combinations(range(4), 2))
        rng.shuffle(patterns)
        for wrist_first in patterns:
            for pos in range(4):
                yield list(reversed(ARMS)) if pos in wrist_first else list(ARMS)


def schedule(*, demo=False):
    if demo:
        layouts = pilot.schedule(demo=True)["panels"][sim.PEG]
        seeds = list(range(1116, 1120))
        points = [3, 5]
    else:
        rng = random.Random(LAYOUT_SEED)
        reserved = excluded()

        def draw(n):
            new = []
            while len(new) < n:
                value = rng.randrange(1_000_000, 2**31)
                if value not in reserved:
                    reserved.add(value)
                    new.append(value)
            return new

        layouts = {k: draw(n) for k, n in (("search", 8), ("validation", 20), ("test", 86))}
        seeds = draw(QUARTETS * 4)
        points = list(design.CHECKPOINTS)
    panels = {sim.PEG: layouts}
    orders = list(balanced_orders())[: len(seeds)]
    groups = [
        {"task": sim.PEG, "block": (i - 1) // 4 + 1, "repetition": i, "seed": seed, "order": order}
        for i, (seed, order) in enumerate(zip(seeds, orders, strict=True), 1)
    ]
    slots = points[-1]
    budget = design.budget(groups, panels, slots, points)
    if demo:
        for key in ("live_call_cap", "completion_token_cap", "request_byte_cap"):
            budget[key] = 0
    return {
        "id": "quartet-rehearsal" if demo else ID,
        "slots": slots,
        "founders": design.FOUNDERS,
        "elite_size": 2,
        "checkpoints": points,
        "panels": panels,
        "groups": groups,
        "quartets": len(groups) // 4,
        "budget": budget,
        "layout_seed": None if demo else LAYOUT_SEED,
        "order_seed": ORDER_SEED,
    }


def materials():
    paths = [
        "quartet/" + filename
        for filename in (
            "PROTOCOL.md",
            "__init__.py",
            "__main__.py",
            "protocol.py",
            "runner.py",
            "decisions.py",
            "metrics.py",
        )
    ]
    paths += [
        "wrist/registration.json",
        "wrist/allocate.py",
        "wrist/allocation/PLAN.md",
        "wrist/check.py",
        "wrist/deployment_results.py",
        "wrist/mixture.py",
        "wrist/deployment/plan.json",
        "wrist/planning/README.md",
        "wrist/plan_search.py",
        "report/branch_plan.py",
        "report/branch_eval.py",
        "tests/test_quartet_protocol.py",
        "tests/test_quartet_metrics.py",
        *[f"report/{name}/plan.json" for name in PANELS],
    ]
    return {**pilot.materials(), **{p: records.file_hash(PROJECT / p) for p in sorted(paths)}}


def registration(head, date, hardware):
    plan = schedule()
    return {
        "id": ID,
        "scope": "prospective independent development replication",
        "schema": 1,
        "code_revision": head,
        "date_utc": date,
        "hardware": hardware,
        "plan": plan,
        "materials": materials(),
        "provider": "https://api.deepseek.com/chat/completions",
        "model": model.MODEL,
        "max_body_bytes": design.MAX_BYTES,
        "max_tokens": design.MAX_TOKENS,
        "prompts": register._prompts(plan),
        "worker_limits": sandbox.LIMITS,
        "action_timeout_s": evaluation.TIMEOUT,
        "simulators": {sim.PEG: register.simulators()[sim.PEG]},
        "primary": "founder rule minus uniform assignment at the same edit count within each quartet, percentage points",
        "secondary": "founder rule minus always fresh, percentage points",
        "unit": "one disjoint quartet with four pairs of searches",
        "useful_pp": 1,
        "precision_goal_half_width_pp": 1,
        "bootstrap_draws": design.BOOTSTRAP,
        "bootstrap_seed": BOOT_SEED,
    }


def freeze():
    if any(p.exists() for p in (LOCK, ALLOCATION, SELECTION, ROOT)):
        raise FileExistsError("Quartet study already exists")
    pilot.verify(runtime=True)
    head = register.git("rev-parse", "HEAD").decode().strip()
    register.git("merge-base", "--is-ancestor", PRIOR, head)
    record = registration(head, records.now(), register.machine())
    logs.write(LOCK, record)
    return record


def verify(*, runtime=False):
    data = logs.read(LOCK)
    expected = registration(data["code_revision"], data["date_utc"], data["hardware"])
    if data != expected:
        raise ValueError("Quartet sources, hypotheses or schedule changed")
    revision = register.publication(LOCK)
    if register.git("rev-parse", revision + "^").decode().strip() != data["code_revision"]:
        raise ValueError("Commit the implementation immediately before the registration")
    register.git("merge-base", "--is-ancestor", PRIOR, data["code_revision"])
    if register.git("diff", "--name-only", data["code_revision"], "HEAD", "--", *data["materials"]):
        raise ValueError("A registered source changed")
    if runtime:
        pilot.require_clean()
        if register.machine() != data["hardware"]:
            raise ValueError("Different execution environment")
    return data


def identity(*, demo, runtime):
    if demo:
        return {
            "id": rehearsal.ID,
            "plan": schedule(demo=True),
            "registration": None,
            "simulators": {sim.PEG: register.simulators()[sim.PEG]},
            "code": records.code(),
        }
    locked = verify(runtime=runtime)
    return {
        "id": ID,
        "plan": locked["plan"],
        "registration": logs.digest(locked),
        "commit": register.publication(LOCK),
        "simulators": locked["simulators"],
        "code": records.code(),
    }


def commitment(path, record, prior):
    if not path.exists() or logs.read(path) != record:
        raise ValueError(f"Freeze and commit {path.name} before continuing")
    commit = register.publication(path)
    register.git("merge-base", "--is-ancestor", prior, commit + "^")
    return commit
