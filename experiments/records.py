"""An experiment owns its inputs and search directories. Reports are derived files."""

import hashlib
import platform
import subprocess
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from benchmarks import splits
from search import logs, variation

from . import config

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class ActiveTimer:
    """Checkpoint measured sessions under the run lock. An unclosed one leaves a lower bound."""

    def __init__(self, root):
        self.path = root / "timing.json"

    def __enter__(self):
        prior = logs.read(self.path) if self.path.exists() else {}
        self.previous = prior.get("active_s", 0)
        self.partial = prior.get("partial", False) or prior.get("running", False)
        self.started = time.perf_counter()
        self.checkpoint()
        return self

    def checkpoint(self, running=True):
        self.active_s = self.previous + (time.perf_counter() - self.started)
        logs.write(
            self.path,
            {"active_s": self.active_s, "running": running, "partial": self.partial},
        )

    def __exit__(self, *exc):
        self.checkpoint(running=False)


def _git(*args):
    try:
        return subprocess.check_output(
            ["git", "-C", REPO, *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def code():
    return {
        "search": logs.code_hash(),
        "manager": logs.digest({p.name: file_hash(p) for p in HERE.glob("*.py")}),
        "splits": file_hash(splits.MANIFEST),
        "dependencies": file_hash(REPO / "uv.lock"),
    }


def _gpus():
    try:
        return subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).splitlines()
    except (OSError, subprocess.SubprocessError):
        return []


def create(root, plan, tapes, source_dir):
    """Snapshot the resolved order and responses so resume never rereads the source spec."""
    config.check_tapes(plan, tapes)
    revision = _git("rev-parse", "HEAD")
    manifest = {
        "schema": 1,
        "created": now(),
        "git": {
            "commit": revision,
            "dirty": bool(_git("status", "--porcelain")) if revision else None,
        },
        "code": code(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "gpus": _gpus(),
        "packages": {
            k: version(k) for k in ("numpy", "mani-skill", "robosuite", "torch", "mujoco")
        },
        "model": logs.generator(plan.jobs[0].config),
        "spec": plan.spec,
        "plan": plan.summary(),
        "inputs": logs.digest(tapes),
    }
    if plan.jobs[0].config.variation or plan.jobs[0].config.peg_start:
        manifest["parent"] = variation.PARENT
    root.mkdir(exist_ok=False, parents=True)
    config.check_frames(plan, source_dir, copy_to=root)
    logs.write(root / "inputs.json", {"transcripts": tapes})
    logs.write(root / "manifest.json", manifest)


def inputs(root):
    manifest = logs.read(root / "manifest.json")
    if manifest["schema"] != 1 or manifest["code"] != code():
        raise ValueError(
            "Experiment code, dependencies or splits changed. Resume in the original checkout."
        )
    plan = config.build(manifest["spec"])
    tapes = logs.read(root / "inputs.json")["transcripts"]
    if manifest["plan"] != plan.summary() or logs.digest(tapes) != manifest["inputs"]:
        raise ValueError("Experiment schedule or recorded inputs changed")
    config.check_tapes(plan, tapes)
    config.check_frames(plan, root)
    return manifest, plan, tapes


def evidence_hash(root):
    """Bind the final result to the raw journals and replay files across code revisions."""
    files = [root / "inputs.json"]
    if (root / "timing.json").exists():
        files.append(root / "timing.json")
    for folder in ("reservations", "searches", "panels", "transcripts"):
        files.extend(
            p
            for p in (root / folder).rglob("*")
            if p.is_file() and p.suffix in (".json", ".py", ".bin")
        )
    if (root / "replay.json").exists():
        files.append(root / "replay.json")
    return logs.digest({str(p.relative_to(root)): file_hash(p) for p in files})


def results(root, *, verify=True):
    """Reading a finished result requires no active simulator, model or original checkout."""
    manifest = logs.read(root / "manifest.json")
    result = logs.read(root / "results.json")
    if result["manifest"] != logs.digest(manifest):
        raise ValueError("Result belongs to another experiment")
    if verify and result["evidence"] != evidence_hash(root):
        raise ValueError(f"Experiment records changed in {root}")
    return manifest, result


def conclusion(root, result):
    if (root / "conclusion.json").is_file():
        note = logs.read(root / "conclusion.json")
        if note["result"] != logs.digest(result):
            raise ValueError("Conclusion belongs to another result")
        return note
    return None


def conclude(root, analysis, finding, next_hypothesis):
    with logs.locked(root):
        _, result = results(root)
        if conclusion(root, result):
            raise FileExistsError("A conclusion is already recorded")
        if not all(s.strip() for s in (analysis, finding, next_hypothesis)):
            raise ValueError("Provide failure analysis, a conclusion and the next hypothesis")
        logs.write(
            root / "conclusion.json",
            {
                "time": now(),
                "result": logs.digest(result),
                "analysis": analysis,
                "finding": finding,
                "next_hypothesis": next_hypothesis,
            },
        )


def history(parent):
    rows = []
    for path in sorted(parent.glob("*/manifest.json")):
        manifest = logs.read(path)
        if "spec" not in manifest:
            continue
        root = path.parent
        finished = (root / "results.json").exists()
        if finished:
            _, final = results(root, verify=False)
            completed = final["usage"]["proposals"]
        else:
            completed = sum(
                len(logs.read(p)["history"])
                for p in (root / "searches").glob("*/*/*/checkpoint.json")
            )
        rows.append(
            {
                "path": str(root),
                "id": manifest["spec"]["id"],
                "created": manifest["created"],
                "mode": manifest["spec"]["mode"],
                "commit": manifest["git"]["commit"],
                "finished": finished,
                "proposals": completed,
                "total": manifest["plan"]["budget"]["proposals"],
            }
        )
    return sorted(rows, key=lambda row: row["created"])
