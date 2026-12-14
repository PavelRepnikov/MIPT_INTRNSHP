"""Create the dated study lock once, then check it against source, schedule and Git."""

import json
import platform
import subprocess
from importlib.metadata import version
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import evaluation, logs, model, population

from . import design

PROJECT = design.PROJECT
LOCK = design.HERE / "registration.json"
SELECTION = design.HERE / "selection.json"
ROOT = PROJECT / "runs" / design.ID
PLANNING = "41815d5cd6fcede50fbdcc8307c0d8a9027c9575"


def git(*args):
    return subprocess.check_output(["git", "-C", PROJECT, *args], stderr=subprocess.DEVNULL)


def publication(path):
    name = path.relative_to(PROJECT)
    try:
        history = git("log", "--reverse", "--diff-filter=A", "--format=%H", "--", name)
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"Commit {name} first in a full Git checkout") from exc
    added = history.decode().splitlines()
    if not added:
        raise ValueError(f"Commit {name} first in a full Git checkout")
    revision = added[0]
    content = path.read_bytes()
    if git("show", f"{revision}:{name}") != content or git("show", f"HEAD:{name}") != content:
        raise ValueError(f"{name} changed after its initial registration")
    return revision


def materials():
    paths = [
        "benchmarks/deepseek.py",
        "benchmarks/splits.py",
        "benchmarks/splits.json",
        "benchmarks/pilot.json",
        "benchmarks/audit.py",
        "experiments/results/peg-short-runs.csv",
        "experiments/results/peg-forward-runs.csv",
        "experiments/results/discovery/searches.csv",
        "experiments/results/discovery/paired/parents.csv",
        "experiments/results/discovery/peg-mechanism.tar.xz",
        "experiments/results/discovery/object-discovery.tar.xz",
        "experiments/results/transfer/episodes.csv",
        "experiments/results/transfer/leaders.csv",
        "search/REPAIR.md",
        "docs/PROTOCOL.md",
        "pyproject.toml",
        "uv.lock",
        "report/replay.py",
        "study/PLANNING.md",
        "study/POWER.md",
        "study/README.md",
    ]
    for pattern in (
        "study/*.py",
        "study/planning/*",
        "experiments/*.py",
        "evaluator/**/*.py",
        "search/**/*.py",
        "tests/test_study*.py",
    ):
        paths.extend(
            p.relative_to(PROJECT).as_posix() for p in PROJECT.glob(pattern) if p.is_file()
        )
    return {name: records.file_hash(PROJECT / name) for name in sorted(paths)}


def machine():
    cpu = next(
        (
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        None,
    )
    return {
        "platform": platform.platform(),
        "cpu": cpu,
        "python": platform.python_version(),
        "gpu_driver": records._gpus(),
        "packages": {
            k: version(k)
            for k in (
                "torch",
                "mani-skill",
                "sapien",
                "gymnasium",
                "robosuite",
                "mujoco",
                "numpy",
                "scipy",
                "matplotlib",
                "numba",
            )
        },
    }


def simulators():
    pilot = json.loads((PROJECT / "benchmarks/pilot.json").read_text())
    return {task: pilot[task]["simulator"] for task in design.TASKS}


def _prompts(plan):
    result = {}
    for job in design.jobs(plan):
        if job.task in result:
            continue
        ideas = population.PEG_IDEAS if job.camera_clearance else population.OBJECT_IDEAS
        bodies = [
            model.request(
                job.task,
                job.max_tokens,
                instruction=idea,
                repair=True,
                camera_clearance=job.camera_clearance,
                placement_entry=job.placement_entry,
                prompt_profile=job.prompt_profile,
            )
            for idea in ideas
        ]
        result[job.task] = {
            "profile": job.prompt_profile,
            "camera_clearance": job.camera_clearance,
            "entry": job.placement_entry,
            "rank_arrivals": job.rank_arrivals,
            "initial_request_sha256": [logs.digest(b) for b in bodies],
            "settings": {k: v for k, v in bodies[0].items() if k != "messages"},
        }
    return result


def registration(revision, date, hardware):
    plan = design.main_plan()
    return {
        "schema": 1,
        "id": design.ID,
        "date_utc": date,
        "code_revision": revision,
        "planning_revision": PLANNING,
        "scope": "exploratory",
        "plan": plan,
        "sources": materials(),
        "hashes": records.code(),
        "hardware": hardware,
        "simulators": simulators(),
        "worker_limits": sandbox.LIMITS,
        "action_timeout_s": evaluation.TIMEOUT,
        "provider": "https://api.deepseek.com/chat/completions",
        "max_body_bytes": design.MAX_BYTES,
        "prompts": _prompts(plan),
        "decisions": {
            "selection": "native validation wins, latest available checkpoint on exact ties",
            "primary": "clearance - phase",
            "discovery": "phase - fresh",
            "tasks": list(design.PRIMARY),
            "weights": [0.5, 0.5],
            "useful_pp": design.USEFUL_PP,
            "bootstrap_draws": design.BOOTSTRAP,
            "bootstrap_seed": design.BOOT_SEED,
        },
    }


def verify(*, history=False, runtime=False):
    data = logs.read(LOCK)
    expected = registration(data["code_revision"], data["date_utc"], data["hardware"])
    if data != expected:
        raise ValueError("The study differs from its frozen implementation, inputs or schedule")
    if history:
        commit = publication(LOCK)
        parent = git("rev-parse", commit + "^").decode().strip()
        if parent != data["code_revision"]:
            raise ValueError("The implementation must precede registration")
        git("merge-base", "--is-ancestor", PLANNING, parent)
        if git("diff", "--name-only", parent, "HEAD", "--", *data["sources"]):
            raise ValueError("A registered source differs from its committed revision")
    if runtime:
        if data["hardware"] != machine():
            raise ValueError("Machine, driver or dependencies differ from registration")
        if git("status", "--porcelain"):
            raise ValueError("Use a clean registered checkout before collecting observations")
    return data


def check_selection(receipt):
    if not SELECTION.exists() or logs.read(SELECTION) != receipt:
        raise ValueError("Missing or different selection for the complete cohort")
    commit = publication(SELECTION)
    git("merge-base", "--is-ancestor", publication(LOCK), commit + "^")
    return commit


def main():
    if LOCK.exists():
        raise FileExistsError("Registration already exists. Use python -m study verify.")
    if git("status", "--porcelain"):
        raise ValueError("Commit all source and protocol changes before registration")
    hardware = machine()
    if not hardware["gpu_driver"]:
        raise ValueError("Record the study GPU and driver before registration")
    revision = git("rev-parse", "HEAD").decode().strip()
    data = registration(revision, records.now()[:10], hardware)
    # Refuse to pin ignored inputs or source absent from the implementation commit.
    git("ls-files", "--error-unmatch", "--", *data["sources"])
    logs.write(LOCK, data)
    print("Created", LOCK.name, "for", revision)


if __name__ == "__main__":
    main()
