"""Freeze the units, panels, sampling rules and implementation before generation."""

import random

from discovery import design as d
from discovery.design import check
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from lessons import tokens
from retention.plan import blocked as earlier
from search import logs, model
from study import register

from . import archive

HERE = archive.HERE
PROJECT = d.PROJECT
ID = "deepseek-contrast-01"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
RECEIPTS = HERE / "receipts"
ARMS = ("standard", "paired")
PHASES = ("fork", "validation", "test")
CAP = 60
SEED = 2026122305
WORKERS = 4
CPUS = (2, 4, 6, 14)
SIZES = dict(zip(PHASES, (6, 12, 128), strict=True))
MATERIALS = (
    "contrast/__init__.py",
    "contrast/__main__.py",
    "contrast/archive.py",
    "contrast/archive.json",
    "contrast/screen.csv",
    "contrast/plan.py",
    "contrast/credit.py",
    "contrast/messages.py",
    "contrast/study.py",
    "contrast/PROTOCOL.md",
    "tests/test_contrast.py",
    "experiments/records.py",
    "study/register.py",
    "pyproject.toml",
    "uv.lock",
    "benchmarks/splits.json",
    "benchmarks/deepseek.py",
    "benchmarks/splits.py",
    "contrast/signals.py",
    *(f"{p}/registration.json" for p in ("discovery", "lessons", "intent", "retention")),
    "retention/results/journal.json",
)


def blocked():
    old = earlier()
    units = logs.read(PROJECT / "retention" / "registration.json")["design"]["units"]
    for u in units.values():
        for seeds in u["panels"].values():
            old.update(seeds)
    return old


def name(case, repeat):
    return f"case-{case:02}/repeat-{repeat:02}"


def allocation(cases):
    """Keep local names fixed, randomize search order and balance API precedence."""
    scenes = random.Random(SEED)
    coins = random.Random(SEED + 1)
    used = blocked()
    order = list(cases)
    coins.shuffle(order)
    flip = coins.randrange(2)
    second = set()
    for i, t in enumerate(archive.TASKS):
        ids = [c["case"] for c in cases if c["task"] == t]
        second.update(coins.sample(ids, 2 + (flip ^ i)))
    schedule = {}
    for c in order:
        k, repeat = c["case"], c["repeat"]
        panels = {}
        for phase, n in SIZES.items():
            group = []
            while len(group) < n:
                seed = scenes.randrange(128, 2**31)
                if seed not in used:
                    used.add(seed)
                    group.append(seed)
            panels[phase] = group
        pairs = []
        for turn, labels in enumerate(("CD", "EF", "GH"), 1):
            ids = dict(zip(ARMS, labels[::-1] if k in second else labels, strict=True))
            send = list(labels[::-1] if turn == 2 else labels)
            pairs.append({"turn": turn, "names": ids, "send": send})
        path = name(k, repeat)
        schedule[path] = {
            "task": c["task"],
            "case": k,
            "repeat": repeat,
            "pairs": pairs,
            "donor": next(
                t["case"] for t in cases if t["task"] != c["task"] and t["repeat"] == repeat
            ),
            "panels": panels,
        }
    return schedule


def design():
    sources = logs.read(archive.FILE)
    units = allocation(sources["cases"])
    ledger = [
        f"{p}/requests/{label}"
        for p, u in units.items()
        for pair in u["pairs"]
        for label in pair["send"]
    ]
    check(len(ledger) == len(set(ledger)) == CAP, "request count")
    inputs = list(MATERIALS)
    for folder in ("discovery", "lessons", "intent", "retention", "evaluator", "search"):
        inputs.extend(
            str(path.relative_to(PROJECT)) for path in sorted((PROJECT / folder).rglob("*.py"))
        )
    return {
        "study": ID,
        "arms": list(ARMS),
        "archive": logs.digest(sources),
        "units": units,
        "order": list(units),
        "ledger": ledger,
        "request_cap": CAP,
        "max_assignments": {
            p: len(units) * n * {"fork": 22, "validation": 18, "test": 3}[p]
            for p, n in SIZES.items()
        },
        "horizon": {k: sim.HORIZONS[d.TASKS[k]] for k in ("peg", "assembly")},
        "cpu": list(CPUS),
        "workers": WORKERS,
        "sandbox": sandbox.LIMITS,
        "model": model.MODEL,
        "max_input": tokens.LIMIT,
        "max_bytes": d.MAX_BYTES,
        "max_output": d.MAX_TOKENS,
        "temperature": 0.6,
        "tokenizer": {
            "url": tokens.URL,
            "sha256": tokens.DIGEST,
            "version": tokens.VERSION,
            "overhead": tokens.FRAMING,
        },
        "materials": {p: records.file_hash(PROJECT / p) for p in inputs},
    }


def freeze():
    check(not any(p.exists() for p in (LOCK, ROOT, RECEIPTS)), "new study")
    check(not register.git("status", "--porcelain"), "clean implementation")
    sources, rows = archive.screen()
    check(
        sources == logs.read(archive.FILE)
        and archive.csv_bytes(rows) == archive.SCREEN.read_bytes(),
        "archive derivation",
    )
    record = design()
    register.git("ls-files", "--error-unmatch", "--", *record["materials"])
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
    check(lock["design"] == design(), "registered sampling experiment")
    if history:
        previous = lock["code_revision"]
        stamp = register.publication(LOCK)
        check(
            register.git("rev-parse", stamp + "^").decode().strip() == previous, "pre-registration"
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
        check(len(commits) == 1, "one publication per decision")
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
