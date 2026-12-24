"""Allocate six independent paired searches, one ledger and new held-out panels."""

import random
from pathlib import Path

from discovery import design as d
from discovery import lab, repeats
from discovery.design import check
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from lessons import plan as prior
from lessons import tokens
from search import logs, model
from study import register

from . import measure, messages

HERE = Path(__file__).resolve().parent
PROJECT = d.PROJECT
ID = "deepseek-intent-01"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
RECEIPTS = HERE / "receipts"
SOURCE = prior.HERE / "receipts/memory.json"
CAP = 60
SEED = 2026122201
COUNT = 3
PHASES = ("fork", "validation", "test")
MATERIALS = (
    "intent/__init__.py",
    "intent/__main__.py",
    "intent/measure.py",
    "intent/messages.py",
    "intent/plan.py",
    "intent/study.py",
    "intent/PROTOCOL.md",
    "tests/test_intent.py",
    "tests/test_intent_study.py",
    "lessons/__init__.py",
    "lessons/study.py",
    "lessons/journal.py",
    "lessons/selection.py",
    "lessons/feedback.py",
    "lessons/diagnostics.py",
    "lessons/_bindings.py",
    "lessons/tables.py",
    "lessons/generate.py",
    "lessons/tokens.py",
    "lessons/plan.py",
    "lessons/registration.json",
    "lessons/receipts/memory.json",
    "discovery/repeats.py",
    "discovery/results.py",
    "experiments/records.py",
    "study/register.py",
    "pyproject.toml",
    "uv.lock",
)


class Comparison(lab.Experiment):
    @property
    def arms(self):
        return messages.ARMS


SPEC = Comparison(
    ("peg", "assembly"),
    seed=SEED,
    common=2,
    rounds=6,
    feedback="fields",
    mode="local",
    train=6,
    validation=16,
    test=128,
)


def orders():
    """Within each task and repeat, each arm goes first exactly twice."""
    base = list(lab.schedule(SPEC))
    rng = random.Random(SEED + 1)
    result = []
    for _ in range(COUNT):
        batch = [s.name for stage, s in base if stage == "prefix"]
        for key in SPEC.tasks:
            first = [0, 0, 1, 1]
            rng.shuffle(first)
            for turn, reverse in enumerate(first, SPEC.common + 1):
                arms = SPEC.arms[::-1] if reverse else SPEC.arms
                batch.extend(d.Slot(key, arm, turn).name for arm in arms)
        check(set(batch) == {s.name for _, s in base} and len(batch) == SPEC.calls, "order")
        result.append(batch)
    return result


def ledger(order):
    return [
        f"search/{repeats.label(i)}/requests/{name}"
        for i, batch in enumerate(order, 1)
        for name in batch
    ]


def _seeds(panels):
    return [s for layout in panels.values() for group in layout.values() for s in group]


def design():
    order = orders()
    slots = ledger(order)
    meta = repeats.plan(lab.describe(SPEC), COUNT)
    old = logs.read(prior.LOCK)["design"]["search"]["panels"]
    fresh = _seeds(meta["panels"])
    check(len(set(fresh)) == len(fresh) and not set(fresh).intersection(_seeds(old)), "new panels")
    check(len(slots) == len(set(slots)) == meta["request_cap"] == CAP, "60 total requests")
    reports = logs.read(SOURCE)["repeats"]
    check(len(reports) == COUNT, "one Kits report per repeat")
    paths = dict.fromkeys((*MATERIALS, *("discovery/" + path for path in meta["inputs"])))
    return {
        "study": ID,
        "arms": list(messages.ARMS),
        "report_sizes": {str(k): v for k, v in messages.LENGTH.items()},
        "metrics": list(measure.METRICS),
        "source_reports": [
            {"digest": logs.digest(r["views"]["text"]["report"]), "tokens": r["views"]["tokens"]}
            for r in reports
        ],
        "model": model.MODEL,
        "request_cap": CAP,
        "order": order,
        "ledger": slots,
        "search": meta,
        "horizon": {k: sim.HORIZONS[d.TASKS[k]] for k in SPEC.tasks},
        "max_input_tokens": tokens.LIMIT,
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
    check(not any(p.exists() for p in (LOCK, ROOT, RECEIPTS)), "new study")
    check(not register.git("status", "--porcelain"), "clean implementation")
    record = design()
    register.git("ls-files", "--error-unmatch", "--", *record["materials"])
    register.publication(SOURCE)
    lock = {
        "code_revision": register.git("rev-parse", "HEAD").decode().strip(),
        "date_utc": records.now(),
        "machine": register.machine(),
        "design": record,
    }
    logs.write(LOCK, lock)
    return logs.digest(lock)


def verify(*, history=True, runtime=False):
    lock = logs.read(LOCK)
    check(lock["design"] == design(), "registered intent experiment")
    if history:
        previous = lock["code_revision"]
        stamp = register.publication(LOCK)
        check(
            register.git("rev-parse", stamp + "^").decode().strip() == previous,
            "pre-registration follows implementation",
        )
        check(
            not register.git(
                "diff", "--name-only", previous, "HEAD", "--", *lock["design"]["materials"]
            ),
            "frozen inputs",
        )
    if runtime:
        check(lock["machine"] == register.machine(), "same execution environment")
    return lock


def documents(phase):
    extra = {"fork": (), "validation": ("choices",), "test": ("result",)}
    return tuple(RECEIPTS / (p + ".json") for p in (phase, *extra[phase]))


def history(through):
    check(through in PHASES, "known stage")
    lock = verify()
    record = {"implementation": lock["code_revision"], "registration": register.publication(LOCK)}
    previous = record["registration"]
    for phase in PHASES:
        commits = {register.publication(f) for f in documents(phase)}
        check(len(commits) == 1, "simultaneous publication of related decisions")
        stamp = commits.pop()
        check(
            previous != stamp
            and register.git("merge-base", previous, stamp).decode().strip() == previous,
            "ordered publication of " + phase,
        )
        record[phase] = stamp
        previous = stamp
        if phase == through:
            break
    return record
