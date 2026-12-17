"""Rules for recombining accepted revisions without adding any motion logic."""

import random
from pathlib import Path

from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, program
from study import register

from .. import feedback
from .. import protocol as p
from ..protocol import require

HERE = Path(__file__).resolve().parent
ID = "peg-phase-subsets-v1"
ROOT = p.ROOT.with_name(ID)
LOCK = HERE / "registration.json"
STAGES = ("screen", "test")
RECEIPTS = (HERE / "choices.json", HERE / "assessment.json")
BITS = {"perceive": 1, "grasp": 2, "transport": 4, "place": 8}
RULES = ("full", "site", "other", "subset")
N = 64
ORDER = 2026121809
TOTAL = {"masked": 494, "usual": 430, "context": 506}


def scenes():
    rng = random.Random(2026121808)
    original = p.schedule()
    used = p.excluded().union(original["survey"], original["test"])
    result = []
    while len(result) < N:
        seed = rng.randrange(1_000_000, 2**31)
        if seed not in used:
            used.add(seed)
            result.append(seed)
    return result


def registration(head, date):
    base = logs.read(p.LOCK)
    paths = [
        "recovery/subsets/" + name
        for name in ("__init__.py", "__main__.py", "design.py", "run.py", "PLAN.md")
    ] + ["tests/test_recovery_subsets.py"]
    return {
        "id": ID,
        "schema": 1,
        "date_utc": date,
        "code_revision": head,
        "parent_experiment": logs.digest(base),
        "inputs": {name: records.file_hash(p.PROJECT / name) for name in paths},
        "original_receipts": {name: logs.digest(logs.read(p.receipt(name))) for name in p.STAGES},
        "new_layouts": scenes(),
        "order": ORDER,
        "rules": list(RULES),
        "new_calls": 0,
        "workers": 8,
        "horizon": sim.HORIZONS[sim.PEG],
        "proper_subsets": TOTAL,
        "screen_positions": 8 * sum(TOTAL.values()),
        "comparison_positions": 48 * N * (1 + len(RULES) * len(p.ARMS)),
        "bootstrap_draws": 10_000,
        "bootstrap_seed": 2026121810,
    }


def freeze():
    p.verify(runtime=True)
    require(not any(path.exists() for path in (LOCK, ROOT, *RECEIPTS)), "fresh study")
    for stage in p.STAGES:
        register.publication(p.receipt(stage))
    head = register.git("rev-parse", "HEAD").decode().strip()
    logs.write(LOCK, registration(head, records.now()))


def identity(runtime=False):
    base = p.verify(runtime=runtime)
    lock = logs.read(LOCK)
    head = lock["code_revision"]
    commit = register.publication(LOCK)
    require(
        lock == registration(head, lock["date_utc"])
        and register.git("rev-parse", commit + "^").decode().strip() == head
        and not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"]),
        "phase experiment registration",
    )
    plan = register.publication(HERE / "PLAN.md")
    original = register.publication(p.receipt("test"))
    register.git("merge-base", "--is-ancestor", plan, original + "^")
    register.git("merge-base", "--is-ancestor", original, head)
    return {
        "id": ID,
        "commit": commit,
        "registration": logs.digest(lock),
        "simulators": base["simulators"],
    }


def mask(before, after):
    return sum(
        bit
        for name, bit in BITS.items()
        if before.phases[name]["hash"] != after.phases[name]["hash"]
    )


def site(before, trials):
    lines = program.definitions(before.source).decode().splitlines()
    locations = {
        (item["line"], item["exception"])
        for trial in trials
        if (item := feedback.excerpt(trial, lines))
    }
    require(len(locations) == 1, "one original diagnostic site")
    line, _ = locations.pop()
    phases = [name for name, span in before.phases.items() if span["start"] <= line <= span["end"]]
    require(len(phases) == 1, "reporting function")
    return BITS[phases[0]]


def masks(full):
    """Use increasing mask order. Exclude the two previously executed endpoints."""
    return [value for value in range(1, full) if value & full == value]


class InvalidAssembly(ValueError):
    """The bounded parser rejected a recombined source."""


def splice(parent, child, value):
    """Copy exact definition lines, then revalidate the whole assembly in isolation."""
    require(value in masks(mask(parent, child)), "proper subset")
    base = program.definitions(parent.source).splitlines(keepends=True)
    donor = program.definitions(child.source).splitlines(keepends=True)
    order = sorted(parent.phases, key=lambda k: parent.phases[k]["start"], reverse=True)
    for name in order:
        if value & BITS[name]:
            old, new = parent.phases[name], child.phases[name]
            base[old["start"] - 1 : old["end"]] = donor[new["start"] - 1 : new["end"]]
    raw = b"".join(base)
    try:
        result = program.validate(raw.decode())
    except ValueError as exc:
        raise InvalidAssembly(str(exc)) from exc
    require(program.definitions(result.source) == raw, "exact assembly")
    for name, bit in BITS.items():
        expected = child if value & bit else parent
        require(result.phases[name]["hash"] == expected.phases[name]["hash"], "donor phase")
    return result


def score(outcomes):
    """Smaller tuples are preferred. No simulator progress or state enters selection."""
    return -outcomes.count("success"), sum(x in evaluation.ERRORS for x in outcomes)


def decide(values, full, location):
    """Use only the original gate on eight complete challenge outcomes."""
    require(
        full in range(16)
        and location in BITS.values()
        and set(values) == {0, full, *masks(full)}
        and len(values[0]) == 8,
        "mask coverage",
    )

    def complete(k):
        return len(values[k]) == 8 and not {"interrupted", "unavailable"}.intersection(values[k])

    require(complete(0), "complete parent")
    passed = [
        k
        for k in sorted(values)
        if k and complete(k) and feedback.gate(values[0], values[k]) == "adopt"
    ]
    winner = min(passed, key=lambda k: (*score(values[k]), k.bit_count(), k), default=0)

    def deploy(k):
        return k if k in passed else 0

    choices = {
        "full": deploy(full),
        "site": deploy(full & location),
        "other": deploy(full & ~location),
        "subset": winner,
    }
    require(tuple(choices) == RULES, "rule order")
    smaller = [
        k
        for k in passed
        if k != full
        and complete(full)
        and all(a <= b for a, b in zip(score(values[k]), score(values[full]), strict=True))
    ]
    return {"selected": choices, "passing": passed, "smaller_as_good": smaller}


def order(decisions, rng):
    """Deduplicate by exact source within a pair, without pooling different parents."""
    parent = decisions["parent"]
    entries = {"parent": parent}
    for arm in p.ARMS:
        proposal = decisions["arms"][arm]
        for rule in RULES:
            k = proposal["selected"][rule]
            policy = proposal["policies"][str(k)] if k else parent
            require(policy, "deployment with a source")
            entries[f"{arm}_{rule}"] = policy
    unique = list(dict.fromkeys(entries.values()))
    rng.shuffle(unique)
    return entries, unique
