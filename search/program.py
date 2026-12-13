"""The model supplies four functions. Only the sandbox runs the assembled program."""

import json
import subprocess
import sys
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


def prepare(content: str) -> tuple[bytes, str]:
    """Return worker bytes and an AST identity. No model code runs on the host."""
    raw = functions(content).encode()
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
    source = raw + DRIVER.encode()
    if len(source) > MAX_SOURCE:
        raise ValueError("program exceeds worker byte limit")
    return source, result["digest"]
