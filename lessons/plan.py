"""Frozen design and budget. No model connection is needed to list or verify a plan."""

import random
from pathlib import Path

from discovery import design as d
from discovery import lab, repeats
from discovery.design import check
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, model
from study import register

from . import memory, source, tokens

HERE = Path(__file__).resolve().parent
PROJECT = d.PROJECT
ID = "deepseek-lessons-01"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
SEED = 2026122119
COUNT = 3
CAP = 60
PHASES = ("memory", "fork", "validation", "test")
MATERIALS = (
    "lessons/__init__.py",
    "lessons/__main__.py",
    "lessons/plan.py",
    "lessons/source.py",
    "lessons/memory.py",
    "lessons/tokens.py",
    "lessons/generate.py",
    "lessons/contrast.py",
    "lessons/study.py",
    "lessons/PROTOCOL.md",
    "tests/test_lessons.py",
    "discovery/repeats.py",
    "discovery/registration.json",
    "discovery/prefix.json",
    "discovery/fork.json",
    "experiments/records.py",
    "study/register.py",
    "pyproject.toml",
    "uv.lock",
)


class Comparison(lab.Experiment):
    @property
    def arms(self):
        return memory.ARMS


SPEC = Comparison(
    ("peg", "assembly"),
    seed=SEED,
    common=3,
    rounds=6,
    feedback="fields",
    train=6,
    validation=16,
    test=128,
)


def orders():
    """Randomize which call in a matched turn goes first. Balance overall and by task."""
    base = list(lab.schedule(SPEC))
    total = COUNT * (SPEC.rounds - SPEC.common)
    rng = random.Random(SEED + 1)
    first = {}
    for i, task in enumerate(SPEC.tasks):
        values = [(i + j) % 2 for j in range(total)]
        rng.shuffle(values)
        first[task] = iter(values)
    result = []
    for _ in range(COUNT):
        order = [slot.name for stage, slot in base if stage == "prefix"]
        for key in SPEC.tasks:
            for turn in range(SPEC.common + 1, SPEC.rounds + 1):
                arms = memory.ARMS[::-1] if next(first[key]) else memory.ARMS
                order.extend(d.Slot(key, arm, turn).name for arm in arms)
        check(set(order) == {s.name for _, s in base} and len(order) == SPEC.calls, "order")
        result.append(order)
    return result


def slots(schedule):
    for kind in ("memory", "search"):
        for i, order in enumerate(schedule, 1):
            for name in memory.EDITORS if kind == "memory" else order:
                yield f"{kind}/{repeats.label(i)}/requests/{name}"


def design():
    sources = source.load()
    order = orders()
    ledger = list(slots(order))
    search = repeats.plan(lab.describe(SPEC), COUNT)
    editors = len(memory.EDITORS) * COUNT
    check(
        len(ledger) == len(set(ledger)) == search["request_cap"] + editors == CAP,
        "global 60-request ledger",
    )
    paths = [*MATERIALS, *("discovery/" + src for src in search["inputs"])]
    return {
        "study": ID,
        "request_cap": CAP,
        "order": order,
        "ledger": ledger,
        "editor_requests": editors,
        "source": source.describe(sources),
        "search": search,
        "arms": list(memory.ARMS),
        "horizon": {k: sim.HORIZONS[d.TASKS[k]] for k in SPEC.tasks},
        "model": model.MODEL,
        "max_input_tokens": tokens.LIMIT,
        "max_editor_output": memory.MAX_OUTPUT,
        "tokenizer": {
            "url": tokens.URL,
            "sha256": tokens.DIGEST,
            "tokenizers": tokens.VERSION,
            "overhead": tokens.FRAMING,
        },
        "sandbox": sandbox.LIMITS,
        "materials": {p: records.file_hash(PROJECT / p) for p in paths},
    }


def freeze():
    check(not LOCK.exists() and not ROOT.exists(), "new experiment")
    check(not register.git("status", "--porcelain"), "clean implementation")
    plan = design()
    register.git("ls-files", "--error-unmatch", "--", *plan["materials"])
    record = {
        "code_revision": register.git("rev-parse", "HEAD").decode().strip(),
        "date_utc": records.now(),
        "machine": register.machine(),
        "design": plan,
    }
    logs.write(LOCK, record)
    return logs.digest(record)


def verify(*, history=True, runtime=False):
    lock = logs.read(LOCK)
    check(lock["design"] == design(), "registered lesson search")
    if history:
        head = lock["code_revision"]
        check(
            register.git("rev-parse", register.publication(LOCK) + "^").decode().strip() == head,
            "pre-registration follows implementation",
        )
        check(
            not register.git(
                "diff", "--name-only", head, "HEAD", "--", *lock["design"]["materials"]
            ),
            "unchanged registered inputs",
        )
    if runtime:
        check(lock["machine"] == register.machine(), "same execution environment")
    return lock
