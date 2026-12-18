"""Freeze the four observed policies, physical exclusions and replication schedule."""

import random
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, program
from study import register

from .. import protocol as p
from ..protocol import require
from ..subsets import design as phases
from ..transfer import design as transfer

ID = "peg-repair-case-v1"
HERE = Path(__file__).resolve().parent
ROOT = p.ROOT.with_name(ID)
LOCK = HERE / "registration.json"
ASSESSMENT = HERE / "assessment.json"
STAGES = ("test",)
RECEIPTS = (ASSESSMENT,)
SLOT, PAIR = 170, 38
N = 2048
ROLES = ("parent", "subset", "full", "other")
MASKS = {"parent": 0, "subset": 1, "full": 15, "other": 11}
SEEDS = {"layouts": 2026121814, "order": 2026121815}


def schedule():
    rng = random.Random(SEEDS["layouts"])
    plan = p.schedule()
    exclude = p.excluded().union(plan["survey"], plan["test"], phases.scenes(), transfer.scenes())
    layouts = []
    while len(layouts) < N:
        seed = rng.randrange(1_000_000, 2**31)
        if seed not in exclude:
            layouts.append(seed)
            exclude.add(seed)
    roles = list(ROLES)
    random.Random(SEEDS["order"]).shuffle(roles)
    return {"seeds": SEEDS, "scenes": layouts, "order": roles}


def source_path(role):
    require(role in ROLES, "case role")
    return HERE / "programs" / (role + ".py.txt")


def policies():
    """Compare the exact bytes with the pre-existing assignment and the required edits."""
    choices = logs.read(phases.RECEIPTS[0])["data"]["decisions"][PAIR - 1]
    row = logs.read(phases.RECEIPTS[1])["data"]["assignments"][PAIR - 1]
    require(
        row["slot"] == choices["slot"] == SLOT
        and choices["arms"]["context"]["selected"]
        == {"full": 15, "site": 0, "other": 11, "subset": 1},
        "original assignment",
    )
    programs = {}
    for role in ROLES:
        label = "parent" if role == "parent" else "context_" + role
        path = source_path(role)
        require(not path.is_symlink() and path.stat().st_size <= 65536, "bounded source")
        data = path.read_bytes()
        require(sandbox.identifier(data) == row["entries"][label], "original program identity")
        body = program.validate(program.definitions(data).decode())
        require(body.source == data, "validated source")
        programs[role] = body
    for role, body in programs.items():
        require(phases.mask(programs["parent"], body) == MASKS[role], "replicated mask")
    for role in ("subset", "other"):
        assembled = phases.splice(programs["parent"], programs["full"], MASKS[role])
        require(assembled.source == programs[role].source, "replicated function bytes")
    return {k: v.source for k, v in programs.items()}


def registration(head, date):
    paths = [
        *(
            "recovery/confirmation/" + name
            for name in ("PLAN.md", "__init__.py", "__main__.py", "design.py", "run.py", "check.py")
        ),
        "tests/test_recovery_confirmation.py",
        "recovery/transfer/registration.json",
        "recovery/subsets/choices.json",
        "recovery/subsets/assessment.json",
    ]
    return {
        "id": ID,
        "schema": 1,
        "date_utc": date,
        "code_revision": head,
        "inputs": {name: records.file_hash(p.PROJECT / name) for name in paths},
        "slot": SLOT,
        "pair": PAIR,
        "masks": MASKS,
        "policies": {k: sandbox.identifier(data) for k, data in policies().items()},
        "original_assessment": logs.digest(logs.read(phases.RECEIPTS[1])),
        "schedule": schedule(),
        "primary": "subset",
        "exception": "KeyError",
        "line": 151,
        "workers": 8,
        "positions": N * len(ROLES),
        "horizon": sim.HORIZONS[sim.PEG],
        "new_calls": 0,
    }


def freeze():
    transfer.identity(runtime=True)
    require(not any(f.exists() for f in (ROOT, LOCK, ASSESSMENT)), "fresh confirmation")
    head = register.git("rev-parse", "HEAD").decode().strip()
    logs.write(LOCK, registration(head, records.now()))


def identity(runtime=False):
    base = transfer.identity(runtime=runtime)
    lock = logs.read(LOCK)
    head = lock["code_revision"]
    commit = register.publication(LOCK)
    paths = [str(source_path(r).relative_to(p.PROJECT)) for r in ROLES]
    require(
        lock == registration(head, lock["date_utc"])
        and register.git("rev-parse", commit + "^").decode().strip() == head
        and not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"], *paths),
        "case registration",
    )
    plan = register.publication(HERE / "PLAN.md")
    register.git(
        "merge-base", "--is-ancestor", register.publication(phases.RECEIPTS[1]), plan + "^"
    )
    register.git("merge-base", "--is-ancestor", plan, head)
    return {
        "id": ID,
        "registration": logs.digest(lock),
        "commit": commit,
        "simulators": base["simulators"],
    }
