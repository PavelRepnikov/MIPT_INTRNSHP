"""An immutable pilot registration, distinct from the original three-task study."""

import random
from itertools import permutations
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, model
from study import design, register, rehearsal

from .capture import ARM

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "peg-feedback-v1"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
SELECTION = HERE / "selection.json"
PRIOR = "9f48366cc9d367daa1bb66de3214fa3b6e6dc39e"
METHODS = ("phase", ARM, "fresh")
REPEATS = 40
LAYOUT_SEED = 2026121607
ORDER_SEED = 2026121608
BOOT_SEED = 2026121609
PANELS = ("race", "cues", "portability")


def excluded():
    used = set(range(128))
    old = design.main_plan()
    used.update(g["seed"] for g in old["groups"])
    for panels in old["panels"].values():
        for seeds in panels.values():
            used.update(seeds)
    for name in PANELS:
        for seeds in logs.read(PROJECT / "report" / name / "plan.json")["panels"].values():
            used.update(seeds)
    return used


def balanced_orders():
    """Six complete permutations per time block, then two reversal pairs."""
    rng = random.Random(ORDER_SEED)
    values = []
    for _ in range(6):
        block = list(permutations(METHODS))
        rng.shuffle(block)
        values.extend(block)
    # Equal count in each pairwise order. Each position occurs 12 to 14 times per arm.
    a, b, c = rng.sample(METHODS, 3)
    last = [(a, b, c), (c, b, a), (b, a, c), (c, a, b)]
    rng.shuffle(last)
    return [list(row) for row in values + last]


def schedule(*, demo=False):
    if demo:
        test = [20, 21]
        layouts = {"search": [0, 2, 43, 6, 8, 9, 10, 11], "validation": [4, 5], "test": test}
        probes = []
        seeds = [1116]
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

        layouts = {k: draw(n) for k, n in (("search", 8), ("validation", 20), ("test", 45))}
        probes = draw(32)
        seeds = draw(REPEATS)
        points = list(design.CHECKPOINTS)
    panels = {sim.PEG: layouts}
    orders = [["fresh", ARM, "phase"]] if demo else balanced_orders()
    groups = []
    for i, (seed, methods) in enumerate(zip(seeds, orders, strict=True), 1):
        groups.append(
            {"task": sim.PEG, "block": i, "repetition": i, "seed": seed, "order": methods}
        )
    slots = points[-1]
    budget = design.budget(groups, panels, slots, points)
    if demo:
        for key in ("live_call_cap", "completion_token_cap", "request_byte_cap"):
            budget[key] = 0
    return {
        "id": "wrist-rehearsal" if demo else ID,
        "slots": slots,
        "founders": design.FOUNDERS,
        "elite_size": 2,
        "checkpoints": points,
        "panels": panels,
        "groups": groups,
        "budget": budget,
        "layout_seed": None if demo else LAYOUT_SEED,
        "order_seed": ORDER_SEED,
        "probe_layouts": probes,
        "probe_cap": budget["searches"] * 2 * len(probes),
    }


def materials():
    paths = [
        "wrist/" + filename
        for filename in (
            "PROTOCOL.md",
            "__init__.py",
            "__main__.py",
            "analysis.py",
            "capture.py",
            "protocol.py",
            "runner.py",
            "recheck.py",
        )
    ]
    paths += [
        "benchmarks/__init__.py",
        "report/__init__.py",
        "report/check_main.py",
        "report/diagnostics.py",
        "report/entry_feedback.py",
        "report/peg_signal.py",
        "report/refit_plan.py",
        "study/registration.json",
        "tests/test_wrist_protocol.py",
        "tests/test_wrist_analysis.py",
        *[f"report/{name}/plan.json" for name in PANELS],
        *(p.relative_to(PROJECT).as_posix() for p in (PROJECT / "collection").glob("*.py")),
    ]
    return {**register.materials(), **{p: records.file_hash(PROJECT / p) for p in sorted(paths)}}


def registration(head, date, hardware):
    plan = schedule()
    return {
        "id": ID,
        "scope": "prospective development pilot",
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
        "primary": "wrist minus phase, native assessment success in percentage points",
        "secondary": ["wrist minus fresh", "phase minus fresh"],
        "useful_pp": 5,
        "bootstrap_draws": design.BOOTSTRAP,
        "bootstrap_seed": BOOT_SEED,
    }


def require_clean():
    if register.git("status", "--porcelain"):
        raise ValueError("Commit the implementation and inputs before live collection")


def freeze():
    if LOCK.exists() or SELECTION.exists() or ROOT.exists():
        raise FileExistsError("The pilot already exists")
    require_clean()
    register.verify(history=True)
    head = register.git("rev-parse", "HEAD").decode().strip()
    register.git("merge-base", "--is-ancestor", PRIOR, head)
    record = registration(head, records.now(), register.machine())
    logs.write(LOCK, record)
    return record


def verify(*, runtime=False):
    data = logs.read(LOCK)
    expected = registration(data["code_revision"], data["date_utc"], data["hardware"])
    if data != expected:
        raise ValueError("Pilot sources, hypotheses or schedule changed")
    revision = register.publication(LOCK)
    if register.git("rev-parse", revision + "^").decode().strip() != data["code_revision"]:
        raise ValueError("Commit the implementation immediately before the registration")
    register.git("merge-base", "--is-ancestor", PRIOR, data["code_revision"])
    if register.git("diff", "--name-only", data["code_revision"], "HEAD", "--", *data["materials"]):
        raise ValueError("A registered source changed")
    if runtime:
        require_clean()
        if register.machine() != data["hardware"]:
            raise ValueError("Different execution environment")
    return data


def identity(*, demo, runtime):
    if demo:
        # The frozen workflow dispatches exclusively to its fixture bank for this ID.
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


def selection(receipt):
    if not SELECTION.exists() or logs.read(SELECTION) != receipt:
        raise ValueError("Commit all pilot choices before scoring")
    commit = register.publication(SELECTION)
    register.git("merge-base", "--is-ancestor", register.publication(LOCK), commit + "^")
    return commit
