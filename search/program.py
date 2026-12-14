"""The model supplies four functions. Only the sandbox runs the assembled program."""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from evaluator.protocol import MAX_SOURCE

from . import _check

DRIVER = """
_phases = (perceive, grasp, transport, place)
_phase = _tick = _cycle = 0
_memory = {}


def act(obs):
    global _phase, _tick, _cycle
    action, done = _phases[_phase](obs, _memory, _tick, _cycle)
    if not isinstance(done, (bool, np.bool_)):
        raise TypeError("expected a boolean transition")
    if done:
        _phase = (_phase + 1) % len(_phases)
        _cycle += int(_phase == 0)
        _tick = 0
    else:
        _tick += 1
    return action
"""


def functions(content):
    lines = content.strip().splitlines()
    if len(lines) >= 2 and lines[0].lower() in {"```", "```python", "```py"} and lines[-1] == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def _inspect(raw):
    if len(raw) > _check.MAX_BYTES:
        raise ValueError(f"phase definitions exceed {_check.MAX_BYTES} bytes")
    try:
        proc = subprocess.run(
            [sys.executable, "-IBS", str(Path(_check.__file__).resolve())],
            input=raw,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=4,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("source exceeded the parser time limit") from exc
    if proc.returncode:
        raise ValueError("source exceeded the parser resource limits")
    result = json.loads(proc.stdout)
    if "error" in result:
        raise ValueError(result["error"])
    return result


@dataclass(frozen=True)
class Program:
    source: bytes
    identity: str
    phases: dict
    changed: list[str]


def definitions(source):
    if not source.endswith(DRIVER.encode()):
        raise ValueError("Parent program has a different driver")
    return source.removesuffix(DRIVER.encode())


def validate(
    content: str, *, anchor: bytes | None = None, allowed: str | None = None, single=False
):
    """Validate all four definitions and splice only the permitted function.

    Compare syntax trees so reformatting cannot earn a mutation. Preserve
    every byte outside the selected definition, including nested helpers.
    """
    raw = functions(content).encode()
    if anchor is not None:
        original = definitions(anchor)
        before = _inspect(original)["phases"]
    if single:
        # Assemble bytes first, then apply all existing syntax, resource,
        # single-phase and semantic checks to the resulting whole program.
        if anchor is None or allowed not in _check.PHASES:
            raise ValueError("A single-function reply needs a parent and a permitted phase")
        span = before[allowed]
        lines = original.splitlines(keepends=True)
        lines[span["start"] - 1 : span["end"]] = [raw]
        raw = b"".join(lines)
    result = _inspect(raw)
    changed = []
    if anchor is not None:
        after = result["phases"]
        changed = [p for p in before if before[p]["hash"] != after[p]["hash"]]
        if allowed is not None:
            if allowed not in before or changed != [allowed]:
                raise ValueError(
                    f"Change only {allowed}. Changed phases: {', '.join(changed) or 'none'}."
                )
            parent, child = before[allowed], after[allowed]
            lines = original.splitlines(keepends=True)
            lines[parent["start"] - 1 : parent["end"]] = raw.splitlines(keepends=True)[
                child["start"] - 1 : child["end"]
            ]
            raw = b"".join(lines)
            assembled = _inspect(raw)
            if assembled["digest"] != result["digest"]:
                raise ValueError("The restricted edit changed another phase")
            result = assembled
    elif allowed is not None:
        raise ValueError("A restricted edit needs a validated parent")
    source = raw + DRIVER.encode()
    if len(source) > MAX_SOURCE:
        raise ValueError("program exceeds worker byte limit")
    return Program(source, result["digest"], result["phases"], changed)


def prepare(content: str) -> tuple[bytes, str]:
    """Return worker bytes and an AST identity. No model code runs on the host."""
    checked = validate(content)
    return checked.source, checked.identity
