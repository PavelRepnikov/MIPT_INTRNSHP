"""Atomic search journal. JSON records are data, including all model responses."""

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

from evaluator import sandbox

from . import model, numeric, variation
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
        *(repo / "evaluator").rglob("*.py"),
        *(repo / "search").rglob("*.py"),
        repo / "benchmarks/deepseek.py",
        repo / "benchmarks/splits.py",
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


def _founders(config, source):
    """Share only the initial model replies. Recompute all evidence on reset."""
    data = read(source)
    original = Config(**data["config"])
    fields = (
        "task",
        "split",
        "scenes",
        "seed",
        "founders",
        "max_tokens",
        "elite_size",
        "camera_clearance",
        "placement_entry",
        "prompt_profile",
        "rank_arrivals",
        "peg_start",
    )
    if any(getattr(config, k) != getattr(original, k) for k in fields):
        raise ValueError("The founder task, scenes, seed and generation settings must match")
    if bool(config.condition) != bool(original.condition):
        raise ValueError("Legacy transcripts use a different founder prompt")
    initial = data["turns"][: config.founders]
    if (
        len(initial) != config.founders
        or config.founders > config.slots
        or any(
            t["decision"]["operation"] != "initialize"
            or t["decision"]["status"] not in ("evaluated", "invalid", "duplicate", "failed")
            for t in initial
        )
    ):
        raise ValueError("Expected a complete set of independent founder replies")
    # Bind the original program and action/outcome stream. Never import
    # feedback from an earlier observer into a new search.
    return [
        {
            "request": turn["request"],
            "generation": turn["generation"],
            "expected": {
                field: turn["decision"][field] for field in ("status", "policy", "behavior")
            },
        }
        for turn in initial
    ]


def generator(config):
    if config.variation:
        return variation.operator(config.variation)
    return numeric.OPERATOR if config.peg_start else model.MODEL


def create(root, config, tape=None, *, founders_from=None, shared_prefix=None):
    if tape is not None and (
        not isinstance(tape, list)
        or len(tape) != config.slots
        or not all(
            isinstance(turn, dict) and {"generation", "request", "decision"} <= turn.keys()
            for turn in tape
        )
    ):
        raise ValueError("Expected one recorded response per slot")
    if founders_from is not None:
        if tape is not None:
            raise ValueError("Offline transcripts already include the founders")
        initial = _founders(config, founders_from)
    if shared_prefix is not None:
        if tape is not None or founders_from is not None:
            raise ValueError("Choose one source of recorded responses")
        if (
            not isinstance(shared_prefix, list)
            or not config.founders <= len(shared_prefix) <= config.slots
        ):
            raise ValueError("A matched prefix must include all founders")
        if not all(
            isinstance(turn, dict) and {"generation", "request", "decision"} <= turn.keys()
            for turn in shared_prefix
        ):
            raise ValueError("Missing turn in matched prefix")
        initial = shared_prefix
    root.mkdir(exist_ok=False, parents=True)
    manifest = {
        "schema": 1,
        "config": config.settings(),
        "code": code_hash(),
        "worker_limits": sandbox.LIMITS,
        "model": generator(config),
        "responses": digest(tape) if tape is not None else None,
    }
    if tape is not None:
        write(root / "responses.json", {"turns": tape})
    if founders_from is not None or shared_prefix is not None:
        manifest["shared_founders"] = digest(initial)
        write(root / "founders.json", {"turns": initial})
    write(root / "manifest.json", manifest)
    save(root, config, [], 0.0)


def shared_founders(root):
    manifest = read(root / "manifest.json")
    if "shared_founders" not in manifest:
        return []
    initial = read(root / "founders.json")["turns"]
    if digest(initial) != manifest["shared_founders"]:
        raise ValueError("Shared founders or edits changed")
    return initial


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
