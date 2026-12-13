"""Atomic search journal. JSON records are data, including all model responses."""

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from evaluator import sandbox

from . import model
from .population import Config, summary


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write(path, data):
    raw = json.dumps({**data, "checksum": digest(data)}, indent=2, allow_nan=False).encode() + b"\n"
    pending = path.with_suffix(".tmp")
    with pending.open("wb") as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())
    pending.replace(path)


def read(path):
    data = json.loads(path.read_text())
    if data.pop("checksum", None) != digest(data):
        raise ValueError(f"Corrupt search record: {path.name}")
    return data


@contextmanager
def locked(root):
    with (root / ".lock").open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("The search directory is already in use") from exc
        yield


def code_hash():
    repo = Path(__file__).resolve().parents[1]
    inputs = [
        *repo.glob("evaluator/*.py"),
        *repo.glob("search/*.py"),
        repo / "benchmarks/deepseek.py",
        repo / "benchmarks/splits.json",
        repo / "uv.lock",
    ]
    return digest(
        {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    )


def folder(root, slot):
    return root / "slots" / f"{slot:04d}"


def artifacts(path):
    # Include the exact replay files, source and requests. Ignore temporary
    # files and videos added after evaluation.
    return digest(
        {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in path.iterdir()
            if f.suffix in (".json", ".py")
        }
    )


def create(root, config, tape=None):
    if tape is not None and (
        not isinstance(tape, list)
        or len(tape) != config.slots
        or not all(
            isinstance(turn, dict) and {"generation", "request", "decision"} <= turn.keys()
            for turn in tape
        )
    ):
        raise ValueError("Expected one recorded response per slot")
    root.mkdir(exist_ok=False, parents=True)
    manifest = {
        "schema": 1,
        "config": asdict(config),
        "code": code_hash(),
        "worker_limits": sandbox.LIMITS,
        "model": model.MODEL,
        "responses": digest(tape) if tape is not None else None,
    }
    if tape is not None:
        write(root / "responses.json", {"turns": tape})
    write(root / "manifest.json", manifest)
    save(root, config, [], 0.0)


def save(root, config, history, elapsed):
    totals = summary(config, history)
    checkpoint = {
        "manifest": digest(read(root / "manifest.json")),
        "elapsed_s": elapsed,
        "summary": totals,
        "history": history,
    }
    write(root / "checkpoint.json", checkpoint)
    return checkpoint


def load(root):
    manifest = read(root / "manifest.json")
    config = Config(**manifest["config"])
    if manifest["schema"] != 1 or manifest["code"] != code_hash():
        raise ValueError("Search code or dependencies changed. Use the original checkout.")
    tape = None
    if manifest["responses"] is not None:
        tape = read(root / "responses.json")["turns"]
        if digest(tape) != manifest["responses"]:
            raise ValueError("Recorded proposals changed")
    state = read(root / "checkpoint.json")
    history = state["history"]
    if state["manifest"] != digest(manifest) or state["summary"] != summary(config, history):
        raise ValueError("Checkpoint does not match the manifest or candidate rankings")
    for slot, row in enumerate(history, 1):
        if row["slot"] != slot or artifacts(folder(root, slot)) != row["artifacts"]:
            raise ValueError(f"Missing or modified artifacts in slot {slot}")
    return config, state, tape
