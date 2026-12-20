"""Freeze the implementation and require a committed selection before testing."""

from evaluator import sandbox
from experiments import records
from search import logs, model
from study import register

from . import collect, prompts
from . import design as d
from .design import check

SOURCES = (
    "__init__.py",
    "__main__.py",
    "_inspect.py",
    "program.py",
    "probes.py",
    "sensors.py",
    "design.py",
    "prompts.py",
    "evolution.py",
    "collect.py",
    "registry.py",
    "run.py",
    "PROTOCOL.md",
)


def registration(head, date, machine):
    materials = [d.HERE / name for name in SOURCES]
    materials += [
        d.PROJECT / name
        for name in (
            "study/register.py",
            "experiments/records.py",
            "tests/test_discovery_program.py",
            "tests/test_discovery_loop.py",
            "pyproject.toml",
            "uv.lock",
        )
    ]
    return {
        "id": d.ID,
        "code_revision": head,
        "date_utc": date,
        "machine": machine,
        "inputs": {p.relative_to(d.PROJECT).as_posix(): records.file_hash(p) for p in materials},
        "evaluator_and_search": logs.code_hash(),
        "worker_limits": sandbox.LIMITS,
        "max_workers": collect.MAX_WORKERS,
        "plan": d.plan(),
        "provider": "https://api.deepseek.com/chat/completions",
        "model": model.MODEL,
        "initial_prompts": {
            k: logs.digest(prompts.request(d.Slot(k, "prefix", 1), {})["body"]) for k in d.TASKS
        },
    }


def freeze():
    check(not any(p.exists() for p in (d.ROOT, d.LOCK, *d.RECEIPTS.values())), "new registration")
    check(not register.git("status", "--porcelain"), "clean revision")
    head = register.git("rev-parse", "HEAD").decode().strip()
    lock = registration(head, records.now(), register.machine())
    register.git("ls-files", "--error-unmatch", "--", *lock["inputs"])
    logs.write(d.LOCK, lock)
    print(d.ID, logs.digest(lock))


def verify(history=True, runtime=False):
    lock = logs.read(d.LOCK)
    head = lock["code_revision"]
    machine = register.machine() if runtime else lock["machine"]
    check(
        lock == registration(head, lock["date_utc"], machine),
        "code, budget, calibration and layout lock",
    )
    if history:
        check(
            register.git("rev-parse", register.publication(d.LOCK) + "^").decode().strip() == head,
            "registration follows implementation",
        )
        check(
            not register.git("diff", "--name-only", head, "HEAD", "--", *lock["inputs"]),
            "immutable design",
        )
    return lock


def context(stage, *, live=False, history=True):
    check(stage in d.STAGES, "registered stage")
    lock = verify(history, runtime=live)
    prior = {}
    prev = logs.digest(lock)
    parent = d.LOCK
    for name in d.STAGES[: d.STAGES.index(stage)]:
        path = d.RECEIPTS[name]
        obj = logs.read(path)
        check(obj["stage"] == name and obj["previous"] == prev, "chain of decisions")
        if history:
            register.git(
                "merge-base",
                "--is-ancestor",
                register.publication(parent),
                register.publication(path) + "^",
            )
        prior[name] = obj
        parent = path
        prev = logs.digest(obj)
    return lock["plan"], prev, prior


def excluded_layouts(stage, key, prior):
    if stage in ("prefix", "fork"):
        return set()
    return {h for item in prior.values() for h in item["tasks"][key]["layouts"].values()}


def load(root, stage, key, prior):
    path = root / stage / key / "decisions.json"
    data = logs.read(path)
    check(logs.digest(data) == prior[stage]["tasks"][key]["decision_digest"], "published decisions")
    return data


def history_for(root, stage, key, prior):
    rows = {}
    if stage != "prefix":
        # The fork may read prefix data for other tasks. Access by the model is
        # narrower still. Only the transfer arm gets other tasks in its prompt.
        for k in d.TASKS if stage == "fork" else (key,):
            rows.update(load(root, "prefix", k, prior)["rows"])
    if stage in ("validation", "test"):
        rows.update(load(root, "fork", key, prior)["rows"])
    return rows
