"""Lock the historical eligibility screen, new layout streams and numerical search."""

import csv
import random
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from guard import common
from guard import protocol as guard
from guard.case import design as fixed
from search import logs
from study import register
from wrist import advance_signal
from wrist import protocol as wrist

from . import motion

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "peg-rewind-v1"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
SELECTION = HERE / "selection.json"
SCREEN = HERE / "cases.json"
FINAL = HERE / "assessment.json"
POPULATION_SEED = 2026121901
SCENE_SEED = 2026121902
ORDER_SEED = 2026121904
GROUPS = 10
CASES = 4
RESERVE = 128
ASSESS = 64
STAGES = ("screen", "search", "assessment")
RECEIPTS = dict(zip(STAGES, (SCREEN, SELECTION, FINAL), strict=True))
VALIDATION = wrist.HERE / "trajectory/results/validation.csv"


def require(ok, label):
    if not ok:
        raise ValueError(f"Rewind check failed: {label}")


def population():
    # The previously reported validation counts motivated the feasibility question.
    # Do not use any of the archived private matches or test outcomes for this draw.
    with VALIDATION.open() as stream:
        counts = Counter(
            r["policy"]
            for r in csv.DictReader(stream)
            if r["travel_source"] == "tip"
            and int(r["updated_start"]) + advance_signal.WINDOW <= motion.LAST_TRIGGER
            and r["outcome"] == "truncated"
        )
    selected = logs.read(wrist.SELECTION)["programs"]
    by_rep = defaultdict(dict)
    for job, choice in sorted(selected.items()):
        task, seed, _ = job.split("/")
        policy = choice["policy"]
        require(task == sim.PEG, "historical task")
        if counts[policy] >= CASES:
            by_rep[int(seed)].setdefault(
                policy,
                {
                    "job": job,
                    "slot": choice["slot"],
                    "policy": policy,
                    "historical_warnings": counts[policy],
                },
            )
    rng = random.Random(POPULATION_SEED)
    groups = sorted(by_rep)
    rng.shuffle(groups)
    parents = []
    for i, seed in enumerate(groups, 1):
        choices = by_rep[seed]
        policy = rng.choice(sorted(choices))
        parents.append({"id": i, "seed": seed, **choices[policy]})
    require(sum(counts.values()) == 264 and len(counts) == 39, "validation census")
    require(len(parents) == 21 == len({p["policy"] for p in parents}), "distinct parents")
    return parents


def program_path(parent):
    return HERE / "programs" / f"{parent['id']:02d}.py.txt"


def source(parent):
    data = program_path(parent).read_bytes()
    require(sandbox.identifier(data) == parent["policy"], "controller identity")
    return data


def extract():
    """Copy the selected controller bytes from the original, restored search journal."""
    for parent in population():
        slot = logs.folder(wrist.ROOT / "search" / parent["job"], parent["slot"])
        data = sandbox.load_source(slot / "program.py")
        require(sandbox.identifier(data) == parent["policy"], "search program")
        path = program_path(parent)
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
        require(source(parent) == data, "saved source")


def blocked():
    old = logs.read(guard.LOCK)["plan"]
    used = common.previous_seeds().union(old["survey"], old["test"], fixed.schedule()["scenes"])
    layouts = common.previous_layouts()
    layouts.update(r["layout"] for r in logs.read(guard.receipt("survey"))["data"]["measurements"])
    for path in (guard.receipt("test"), fixed.ASSESSMENT):
        layouts.update(logs.read(path)["data"]["layouts"])
    layouts.discard(None)
    return used, layouts


def schedule():
    parents = population()
    used, layouts = blocked()
    seeds = common.draw(SCENE_SEED, RESERVE * (GROUPS + 1) + ASSESS, used)
    require(used.isdisjoint(seeds) and len(set(seeds)) == len(seeds), "fresh independent panels")
    for p in parents:
        source(p)
    return {
        "population_seed": POPULATION_SEED,
        "scene_seed": SCENE_SEED,
        "menu_seed": motion.MENU_SEED,
        "order_seed": ORDER_SEED,
        "parents": parents,
        "screen": {str(i + 1): seeds[i * RESERVE : (i + 1) * RESERVE] for i in range(GROUPS + 1)},
        "assessment": seeds[-ASSESS:],
        "excluded_seeds": logs.digest(sorted(used)),
        "excluded_layouts": logs.digest(sorted(layouts)),
        "menu": [asdict(m) for m in motion.menu()],
    }


def registration(revision, date, hardware):
    inputs = [
        HERE / name
        for name in (
            "PLAN.md",
            "__init__.py",
            "__main__.py",
            "design.py",
            "motion.py",
            "engine.py",
            "scoring.py",
            "run.py",
        )
    ]
    inputs.extend(
        [
            VALIDATION,
            wrist.SELECTION,
            guard.LOCK,
            guard.receipt("survey"),
            guard.receipt("test"),
            fixed.ASSESSMENT,
            PROJECT / "tests/test_rewind.py",
            PROJECT / "pyproject.toml",
            PROJECT / "wrist/advance_signal.py",
            PROJECT / "wrist/tip_motion.py",
            PROJECT / "guard/common.py",
            PROJECT / "report/approach.py",
        ]
    )
    inputs.extend(program_path(p) for p in population())
    return {
        "id": ID,
        "code_revision": revision,
        "date_utc": date,
        "hardware": hardware,
        "inputs": {str(p.relative_to(PROJECT)): records.file_hash(p) for p in sorted(inputs)},
        "evaluator_and_search": logs.code_hash(),
        "task": sim.PEG,
        "limit": sim.HORIZONS[sim.PEG],
        "live_requests": 0,
        "max_workers": 8,
        "plan": schedule(),
    }


def freeze():
    require(not any(p.exists() for p in (LOCK, ROOT, *RECEIPTS.values())), "new experiment")
    require(not register.git("status", "--porcelain"), "clean source revision")
    revision = register.git("rev-parse", "HEAD").decode().strip()
    lock = registration(revision, records.now(), register.machine())
    register.git("ls-files", "--error-unmatch", "--", *lock["inputs"])
    logs.write(LOCK, lock)


def verify(runtime=False, history=True):
    lock = logs.read(LOCK)
    revision = lock["code_revision"]
    require(lock == registration(revision, lock["date_utc"], lock["hardware"]), "registration")
    if runtime:
        require(lock["hardware"] == register.machine(), "collection environment")
    if history:
        commit = register.publication(LOCK)
        require(
            register.git("rev-parse", commit + "^").decode().strip() == revision, "freeze parent"
        )
        require(
            not register.git("diff", "--name-only", revision, "HEAD", "--", *lock["inputs"]),
            "committed inputs",
        )
    return lock
