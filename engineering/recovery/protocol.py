"""Freeze the experiment, including eligibility, panel order and evaluation caps."""

import random
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from quartet import protocol as previous
from search import evaluation, logs, model
from study import design, register
from wrist.protocol import require_clean

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "peg-recovery-v1"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
PRIOR = "965c38f3694bb93f26a25c8a895ba4430fa4482b"
STAGES = ("survey", "parents", "repairs", "test")
RECEIPTS = dict(zip(STAGES, ("panels", "pairs", "deployment", "assessment"), strict=True))
ARMS = ("masked", "usual", "context")
OPTIONS = ("parent", *ARMS)
IDEAS = ("balanced", "white_end", "independent")
N = 600
LIMIT = 72
MAX_POSITIONS = 19776
SURVEY = 128
MAX_TEST = 128
SEEDS = {
    "layouts": 2026121801,
    "ideas": 2026121802,
    "panels": 2026121803,
    "priority": 2026121804,
    "prompts": 2026121805,
    "test": 2026121806,
    "bootstrap": 2026121807,
}
FILES = (
    "__init__.py",
    "__main__.py",
    "protocol.py",
    "feedback.py",
    "panels.py",
    "collect.py",
    "metrics.py",
    "PROTOCOL.md",
)


def require(ok, label):
    if not ok:
        raise ValueError(f"Inconsistent {label}")


def receipt(stage):
    return HERE / (RECEIPTS[stage] + ".json")


def excluded():
    seeds = previous.excluded()
    old = previous.schedule()
    for layouts in old["panels"][sim.PEG].values():
        seeds.update(layouts)
    seeds.update(g["seed"] for g in old["groups"])
    return seeds


def schedule(*, demo=False):
    rng = random.Random(SEEDS["layouts"])
    used = excluded()

    def draw(n):
        values = []
        while len(values) < n:
            value = rng.randrange(1_000_000, 2**31)
            if value not in used:
                values.append(value)
                used.add(value)
        return values

    if demo:
        # Only the offline smoke test can see these published starts or programs.
        survey = [
            374829143,
            1701373837,
            620971819,
            857474555,
            1083115852,
            1791673772,
            459999688,
            1065379699,
        ]
        test = [915224648, 1463912019, 1615874722, 1736021936]
    else:
        survey, test = draw(SURVEY), draw(MAX_TEST)
    n, limit = (3, 1) if demo else (N, LIMIT)
    priorities = list(range(1, n + 1))
    random.Random(SEEDS["priority"]).shuffle(priorities)
    ideas, prompts, tests = (random.Random(SEEDS[k]) for k in ("ideas", "prompts", "test"))
    return {
        "demo": demo,
        "seeds": SEEDS,
        "survey": survey,
        "test": test,
        "instructions": [idea for _ in range(n // 3) for idea in ideas.sample(IDEAS, 3)],
        "priority": priorities,
        "prompt_order": [prompts.sample(ARMS, 3) for _ in range(limit)],
        "test_order": [tests.sample(OPTIONS, 4) for _ in range(limit)],
        "max_parents": limit,
        "drafts": n,
        "call_cap": 0 if demo else n + 3 * limit,
        "position_cap": 72 if demo else MAX_POSITIONS,
        "horizon": sim.HORIZONS[sim.PEG],
    }


def budget(plan, n):
    require(0 <= n <= plan["max_parents"], "parent count")
    reserved = len(plan["survey"]) + 8 * plan["drafts"] + 24 * n
    m = min(len(plan["test"]), (plan["position_cap"] - reserved) // (4 * n)) if n else 0
    require(not n or m > 0, "test capacity")
    return {
        "selected": n,
        "held_out": m,
        "calls": 0 if plan["demo"] else plan["drafts"] + 3 * n,
        "reset_only": len(plan["survey"]),
        "diagnostic": reserved - len(plan["survey"]),
        "assessment": 4 * n * m,
        "positions": reserved + 4 * n * m,
    }


def materials():
    paths = [f"recovery/{name}" for name in FILES]
    paths.extend(
        (
            "quartet/registration.json",
            "quartet/overlap.json",
            "quartet/videos/wrist.py.txt",
            "quartet/videos/fresh.py.txt",
            "quartet/protocol.py",
            "quartet/verification/inspection/README.md",
            "quartet/verification/inspection/summary.json",
            "tests/test_recovery_design.py",
            "tests/test_recovery_metrics.py",
        )
    )
    paths.extend(f"collection/{name}.py" for name in ("__init__", "__main__", "pool"))
    return {**previous.materials(), **{p: records.file_hash(PROJECT / p) for p in sorted(paths)}}


def registration(head, date, hardware):
    from . import feedback

    return {
        "id": ID,
        "schema": 1,
        "code_revision": head,
        "date_utc": date,
        "hardware": hardware,
        "plan": schedule(),
        "materials": materials(),
        "provider": "https://api.deepseek.com/chat/completions",
        "model": model.MODEL,
        "max_tokens": design.MAX_TOKENS,
        "max_body_bytes": design.MAX_BYTES,
        "worker_limits": sandbox.LIMITS,
        "action_timeout_s": evaluation.TIMEOUT,
        "simulators": {sim.PEG: register.simulators()[sim.PEG]},
        "initial_request_sha256": {k: logs.digest(feedback.initial(k)) for k in IDEAS},
        "primary": "context minus usual deployed native success, percentage points",
        "secondary": "usual minus context deployed policy failure rate, percentage points",
        "unit": "one randomly ordered matched set of revisions for a distinct failing parent",
        "smallest_useful_primary_pp": 1,
        "bootstrap_draws": 10000,
    }


def freeze():
    require_clean()
    if any(p.exists() for p in (LOCK, ROOT, *(receipt(s) for s in STAGES))):
        raise FileExistsError("Recovery study already exists")
    previous.verify(runtime=True)
    head = register.git("rev-parse", "HEAD").decode().strip()
    register.git("merge-base", "--is-ancestor", PRIOR, head)
    item = registration(head, records.now(), register.machine())
    logs.write(LOCK, item)
    return item


def verify(*, runtime=False):
    item = logs.read(LOCK)
    head = item["code_revision"]
    require(item == registration(head, item["date_utc"], item["hardware"]), "registered inputs")
    publication = register.publication(LOCK)
    register.git("merge-base", "--is-ancestor", PRIOR, head)
    require(
        register.git("rev-parse", publication + "^").decode().strip() == head, "registration order"
    )
    require(
        not register.git("diff", "--name-only", head, "HEAD", "--", *item["materials"]), "materials"
    )
    if runtime:
        require_clean()
        require(item["hardware"] == register.machine(), "runtime")
    return item


def identity(*, demo=False, runtime=False):
    if demo:
        return {
            "id": "recovery-rehearsal",
            "plan": schedule(demo=True),
            "registration": None,
            "simulators": {sim.PEG: register.simulators()[sim.PEG]},
            "commit": None,
        }
    item = verify(runtime=runtime)
    return {
        "id": ID,
        "plan": item["plan"],
        "registration": logs.digest(item),
        "simulators": item["simulators"],
        "commit": register.publication(LOCK),
    }
