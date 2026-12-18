"""Prespecified source selection, single-function changes and fresh-panel order."""

import hashlib
import random
from itertools import product
from pathlib import Path

from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, program
from study import register

from .. import protocol as p
from ..protocol import require
from ..subsets import design as phases
from . import inputs

ID = "peg-repair-transfer-v1"
ROOT = p.ROOT.with_name(ID)
HERE = Path(__file__).resolve().parent
LOCK = HERE / "registration.json"
STAGES = ("screen", "test")
RECEIPTS = (HERE / "choices.json", HERE / "assessment.json")
ARMS = ("draft", *p.ARMS)
FUNCTIONS = tuple(phases.BITS)
M, N = 20, 512
SEEDS = {"priority": 2026121811, "layouts": 2026121812, "order": 2026121813}
BUDGET = {"screen": 30760, "test": 5120}


def scenes():
    rng = random.Random(SEEDS["layouts"])
    plan = p.schedule()
    used = p.excluded().union(plan["survey"], plan["test"], phases.scenes())
    result = []
    while len(result) < N:
        seed = rng.randrange(1_000_000, 2**31)
        if seed not in used:
            used.add(seed)
            result.append(seed)
    return result


def registration(head, date, sources):
    counts, recipients = sources
    paths = [
        *(
            f"recovery/transfer/{name}"
            for name in (
                "PLAN.md",
                "__init__.py",
                "__main__.py",
                "design.py",
                "inputs.py",
                "run.py",
            )
        ),
        "tests/test_recovery_transfer.py",
        "recovery/subsets/registration.json",
        "recovery/subsets/assessment.json",
        *inputs.files(),
    ]
    return {
        "id": ID,
        "schema": 1,
        "date_utc": date,
        "code_revision": head,
        "inputs": {name: records.file_hash(p.PROJECT / name) for name in paths},
        "original_receipts": {name: logs.digest(logs.read(p.receipt(name))) for name in p.STAGES},
        "scan": counts,
        "recipients": [
            {
                **r.info,
                "frames": {str(s): hashlib.sha256(raw).hexdigest() for s, raw in r.frames.items()},
            }
            for r in recipients
        ],
        "arms": list(ARMS),
        "functions": list(FUNCTIONS),
        "new_layouts": scenes(),
        "seeds": SEEDS,
        "positions": BUDGET,
        "new_calls": 0,
        "workers": 8,
        "horizon": sim.HORIZONS[sim.PEG],
    }


def freeze():
    phases.identity(runtime=True)
    require(not any(f.exists() for f in (ROOT, LOCK, *RECEIPTS)), "fresh transfer study")
    register.publication(phases.RECEIPTS[1])
    head = register.git("rev-parse", "HEAD").decode().strip()
    logs.write(LOCK, registration(head, records.now(), inputs.load()))


def identity(runtime=False, sources=None):
    base = phases.identity(runtime=runtime)
    lock = logs.read(LOCK)
    head = lock["code_revision"]
    commit = register.publication(LOCK)
    require(
        lock == registration(head, lock["date_utc"], sources or inputs.load())
        and register.git("rev-parse", commit + "^").decode().strip() == head
        and not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"]),
        "transfer registration",
    )
    for file in (HERE / "PLAN.md", phases.RECEIPTS[1]):
        register.git("merge-base", "--is-ancestor", register.publication(file), head)
    return {
        "id": ID,
        "commit": commit,
        "registration": logs.digest(lock),
        "simulators": base["simulators"],
    }


def priority(rng):
    choices = list(product(range(1, 49), FUNCTIONS))
    rng.shuffle(choices)
    return choices


def definition(source, name):
    lines = program.definitions(source.source).splitlines(keepends=True)
    span = source.phases[name]
    return b"".join(lines[span["start"] - 1 : span["end"]])


def replace(recipient, name, raw):
    """The parser runs in its own bounded process. Never run the controller on the host."""
    modified = program.validate(raw.decode(), anchor=recipient.source, allowed=name, single=True)
    lines = program.definitions(recipient.source).splitlines(keepends=True)
    span = recipient.phases[name]
    lines[span["start"] - 1 : span["end"]] = [raw]
    require(
        modified.changed == [name] and program.definitions(modified.source) == b"".join(lines),
        "exact donor function and unchanged surrounding bytes",
    )
    return modified


def faults(values):
    return sum(x in evaluation.ERRORS for x in values)


def complete(values):
    valid = {"success", "truncated", "step_limit", "terminated", *evaluation.ERRORS}
    return len(values) == M and set(values).issubset(valid)


def gate(before, after):
    require(complete(before), "complete recipient")
    if not complete(after):
        return "incomplete"
    if faults(after) >= faults(before):
        return "no_reduction"
    if any(x == "success" and y != "success" for x, y in zip(before, after, strict=True)):
        return "lost_success"
    return "adopt"


def select(rows, outcomes):
    """Rank qualifying transfers with the same priority in each donor condition."""
    selected = {}
    before = outcomes["policy000"]
    require(complete(before), "original observation vector")
    for arm in ARMS:
        passed = [
            r
            for r in rows
            if r["arm"] == arm and r["name"] and gate(before, outcomes[r["name"]]) == "adopt"
        ]

        def score(row):
            values = outcomes[row["name"]]
            return -values.count("success"), faults(values), row["priority"]

        selected[arm] = min(passed, key=score)["priority"] if passed else None
    return selected


def order(decision, rng):
    entries = {"recipient": decision["policy"]}
    for arm in ARMS:
        rank = decision["selected"][arm]
        entries[arm] = (
            decision["policy"]
            if rank is None
            else next(
                row["policy"]
                for row in decision["rows"]
                if row["arm"] == arm and row["priority"] == rank
            )
        )
    unique = list(dict.fromkeys(entries.values()))
    require(all(unique), "available deployments")
    rng.shuffle(unique)
    return entries, unique
