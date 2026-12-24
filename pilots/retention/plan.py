"""Freeze the units, panels, parent interventions and implementation before generation."""

import json
import random

from benchmarks import splits
from discovery import design as d
from discovery.design import check
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from lessons import tokens
from search import logs, model
from study import register

from . import archive

HERE = archive.HERE
PROJECT = d.PROJECT
ID = "deepseek-retention-01"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
RECEIPTS = HERE / "receipts"
ARMS = ("recent", "hold")
PHASES = ("fork", "validation", "test")
CAP = 60
SEED = 2026122301
WORKERS = 4
CPUS = (2, 4, 6, 14)
SIZES = dict(zip(PHASES, (6, 16, 128), strict=True))
MATERIALS = (
    "retention/__init__.py",
    "retention/__main__.py",
    "retention/archive.py",
    "retention/archive.json",
    "retention/screen.csv",
    "retention/plan.py",
    "retention/credit.py",
    "retention/messages.py",
    "retention/study.py",
    "retention/PROTOCOL.md",
    "tests/test_retention.py",
    "experiments/records.py",
    "study/register.py",
    "pyproject.toml",
    "uv.lock",
    "benchmarks/splits.json",
    "benchmarks/deepseek.py",
    "benchmarks/splits.py",
    "intent/archives/training.json",
    "intent/receipts/signals.json",
    *(f"{p}/registration.json" for p in archive.PILOTS),
    *(f"{p}/results/journal.json" for p in archive.PILOTS),
)


def blocked():
    old = set(range(128))
    groups = [json.loads(splits.MANIFEST.read_bytes())["scenes"]]
    for study in archive.PILOTS:
        lock = logs.read(PROJECT / study / "registration.json")
        groups.append(
            lock["plan"]["layouts"] if study == "discovery" else lock["design"]["search"]["panels"]
        )
    for panels in groups:
        for layout in panels.values():
            for seeds in layout.values():
                if isinstance(seeds, list):
                    old.update(seeds)
    return old


def name(case, repeat):
    return f"case-{case:02}/repeat-{repeat:02}"


def allocation(cases):
    """Counterbalance four peg cases, alternate send order and flip repeat two."""
    scenes = random.Random(SEED)
    coins = random.Random(SEED + 1)
    used = blocked()
    pegs = [c["case"] for c in cases if c["task"] == "peg"]
    check(len(pegs) == 4, "four peg cases")
    flips = {c["case"]: [] for c in cases}
    for _ in range(5):
        reverse = coins.sample(pegs, 2)
        for k, bits in flips.items():
            bits.append(int(k in reverse) if k in pegs else coins.getrandbits(1))
    schedule = {}
    for repeat in (1, 2):
        order = list(cases)
        coins.shuffle(order)
        for c in order:
            k = c["case"]
            bits = [x ^ (repeat - 1) for x in flips[k]]
            panels = {}
            for phase, n in SIZES.items():
                group = []
                while len(group) < n:
                    seed = scenes.randrange(128, 2**31)
                    if seed not in used:
                        used.add(seed)
                        group.append(seed)
                panels[phase] = group

            def mapping(labels, reverse):
                return dict(zip(ARMS, labels[::-1] if reverse else labels, strict=True))

            pairs = []
            for turn, labels in enumerate(("CD", "EF", "GH"), 1):
                ids = mapping(labels, bits[turn])
                arms = ARMS[::-1] if (bits[4] ^ (turn % 2 == 0)) else ARMS
                pairs.append({"turn": turn, "names": ids, "send": [ids[a] for a in arms]})
            schedule[name(k, repeat)] = {
                "task": c["task"],
                "case": k,
                "repeat": repeat,
                "anchors": mapping("AB", bits[0]),
                "pairs": pairs,
                "donor": 4 if c["task"] == "assembly" else 3,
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
    for folder in ("discovery", "lessons", "intent", "evaluator", "search"):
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
            p: len(units) * n * (4 if p == "test" else 20) for p, n in SIZES.items()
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
    check(lock["design"] == design(), "registered parent experiment")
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
