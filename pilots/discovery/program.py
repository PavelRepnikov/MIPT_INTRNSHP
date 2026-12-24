"""Bind the experiment index and empty memory. No controller code on the host."""

import json
import re
import subprocess
import sys
from pathlib import Path

from evaluator import protocol
from search.program import functions

from . import _inspect

HEADER = """V = {v}
mem = {{}}
__note = ()
def trace(*values):
    global __note
    __note = values
"""
OFFSET = HEADER.count("\n")
FIELDS = ("hypothesis", "expect", "variants", "signals", "learned", "transfer")
NOTE = re.compile(r"^#\s*(" + "|".join(FIELDS) + r")\s*[:=-]\s*(.+)", re.IGNORECASE | re.MULTILINE)


def notes(text):
    """Treat all claims as model-authored text, including claims about transfer."""
    return {k.lower(): v.strip()[:360] for k, v in NOTE.findall(text)}


def inspect(text):
    raw = functions(text).encode("utf-8")
    if len(raw) > _inspect.MAX_SOURCE:
        raise ValueError("Program exceeds 24 KiB")
    try:
        proc = subprocess.run(
            [sys.executable, "-IBS", str(Path(_inspect.__file__).resolve())],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
            env={},
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Policy parser timeout") from exc
    if proc.returncode:
        raise ValueError("Policy parser resource limit")
    data = json.loads(proc.stdout)
    if "error" in data:
        raise ValueError(data["error"])
    return data


def bind(text, v):
    if type(v) is not int or v not in (0, 1, 2):
        raise ValueError("Invalid trial index")
    raw = functions(text).encode("utf-8")
    if len(raw) > _inspect.MAX_SOURCE:
        raise ValueError("Program exceeds 24 KiB")
    source = HEADER.format(v=v).encode() + raw
    if len(source) > protocol.MAX_SOURCE:
        raise ValueError("Policy exceeds sandbox limit")
    return source


def diagnosis(fault):
    """Translate a validated worker exception line to the model's original source."""
    item = {}
    if fault.get("exception") in protocol.EXCEPTIONS:
        item["exception"] = fault["exception"]
    if type(fault.get("line")) is int and OFFSET < fault["line"] <= _inspect.MAX_SOURCE + OFFSET:
        item["line"] = fault["line"] - OFFSET
    return item
