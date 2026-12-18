"""Independent random streams, registrations and physical layout exclusions."""

import json
import random
from pathlib import Path

from experiments import records
from recovery import protocol as previous
from recovery.confirmation import design as fixed
from recovery.protocol import require
from recovery.subsets import design as phases
from recovery.transfer import design as transfer
from recovery.transfer.run import prior_layouts
from search import logs
from study import register

BASE = "f2e247deee69d028f40345b85f1d35be5cce67ce"
PLAN = "7be0606012f5ee6e4ec7d615fd766fcb7981eb75"
HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PAST = (
    "quartet/overlap.json",
    "recovery/registration.json",
    "recovery/panels.json",
    "recovery/assessment.json",
    "recovery/subsets/assessment.json",
    "recovery/transfer/assessment.json",
    "recovery/confirmation/registration.json",
    "recovery/confirmation/assessment.json",
)
CORE = (
    "guard/PLAN.md",
    "guard/__init__.py",
    "guard/common.py",
    "guard/branch.py",
    "recovery/confirmation/design.py",
    "recovery/subsets/run.py",
    "recovery/transfer/run.py",
    "recovery/confirmation/programs/parent.py.txt",
    "recovery/confirmation/programs/subset.py.txt",
    "tests/test_guard_branch.py",
)


def previous_seeds():
    plan = previous.schedule()
    past = json.loads((PROJECT / "quartet/overlap.json").read_bytes())["panels"]
    return previous.excluded().union(
        plan["survey"],
        plan["test"],
        phases.scenes(),
        transfer.scenes(),
        fixed.schedule()["scenes"],
        (int(seed) for panel in past.values() for seed in panel),
    )


def previous_layouts():
    used = prior_layouts()
    for path in (transfer.RECEIPTS[1], fixed.ASSESSMENT):
        items = logs.read(path)["data"]["layouts"]
        require(
            None not in items and len(set(items)) == len(items) and used.isdisjoint(items),
            "historical panel",
        )
        used.update(items)
    return used


def draw(seed, n, blocked):
    rng = random.Random(seed)
    used = set(blocked)
    out = []
    while len(out) < n:
        x = rng.randrange(1_000_000, 2**31)
        if x not in used:
            used.add(x)
            out.append(x)
    return out


def inputs(files):
    return {f: records.file_hash(PROJECT / f) for f in sorted({*CORE, *PAST, *files})}


def check_lock(lock, registration):
    data = logs.read(lock)
    head = data["code_revision"]
    commit = register.publication(lock)
    register.git("merge-base", "--is-ancestor", BASE, PLAN)
    register.git("merge-base", "--is-ancestor", PLAN, head)
    require(
        register.git("show", PLAN + ":guard/PLAN.md") == (HERE / "PLAN.md").read_bytes()
        and register.git("rev-parse", commit + "^").decode().strip() == head
        and not register.git("diff", "--name-only", head, "HEAD", "--", *data["inputs"])
        and data == registration(head, data["date_utc"]),
        "guard registration",
    )
    return commit, data


def verify_environment(runtime):
    base = previous.verify(runtime=runtime)
    register.git("merge-base", "--is-ancestor", register.publication(fixed.ASSESSMENT), BASE)
    return base


def identity(lock, registration, runtime=False):
    base = verify_environment(runtime)
    commit, data = check_lock(lock, registration)
    return {
        "id": data["id"],
        "registration": logs.digest(data),
        "commit": commit,
        "simulators": base["simulators"],
    }


def freeze(lock, root, receipts, registration):
    verify_environment(True)
    head = register.git("rev-parse", "HEAD").decode().strip()
    register.git("merge-base", "--is-ancestor", PLAN, head)
    require(not any(f.exists() for f in (lock, root, *receipts)), "fresh study")
    require(
        register.git("show", PLAN + ":guard/PLAN.md") == (HERE / "PLAN.md").read_bytes(),
        "locked plan",
    )
    logs.write(lock, registration(head, records.now()))
