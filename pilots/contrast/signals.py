"""Self-reports from an isolated replay. Never infer a zero from binary padding."""

import re

from discovery import program
from evaluator import protocol

FIELDS = ("parent", "run", "effect", "bet")
EXTRA = re.compile(r"#[ \t]*(PARENT|RUN|EFFECT|BET)[ \t]*:[ \t]*(.*)", re.IGNORECASE)

# A short 255 call would otherwise be zero-padded by the legacy binary protocol.
# Preserve the line offset used by the sandbox and give the last 255 call precedence
# over incidental debug tags on that step. The shadow clears __note before each step.
SET_NOTE = (
    "    __note = ((values if len(values) >= 3 else (255,2,2)) "
    "if values and values[0] == 255 else "
    "(__note if __note and __note[0] == 255 else values))"
)
HEADER = program.HEADER.replace("    __note = values", SET_NOTE)


def bind(text, v):
    source = program.bind(text, v)
    raw = source.removeprefix(program.HEADER.format(v=v).encode())
    body = HEADER.format(v=v).encode() + raw
    if len(body) > protocol.MAX_SOURCE:
        raise ValueError("Instrumented policy exceeds sandbox limit")
    return body


def declarations(text):
    """Only unambiguous declarations in the leading block of comments count."""
    found = {k: [] for k in FIELDS}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            break
        if note := EXTRA.fullmatch(line):
            found[note[1].lower()].append(note[2].strip()[:360])
    return {k: x[0] if len(x) == 1 else "" for k, x in found.items()}


def bet(value):
    """Prediction of which of two variants more often reports R followed by E."""
    if (m := re.fullmatch(r"([012])\s*>\s*([012])", value)) and m[1] != m[2]:
        return int(m[1]), int(m[2])
    return None


def read(item):
    """One result per episode. Time zero precedes command zero.

    Values of -1 abstain. A malformed record invalidates both fields for this episode.
    An observed zero means some explicit negatives with no positive in that window.
    The separate coverage counts allow stricter checks for sparse reporting.
    """
    default = {
        "status": "missing",
        "samples": 0,
        "checks": 0,
        "after_checks": 0,
        "run": None,
        "witness": None,
        "effect": None,
        "run_at": None,
        "witness_at": None,
        "effect_at": None,
    }
    probe = item and item["notes"]
    if not probe or probe["status"] != "matched":
        return {**default, "status": probe["status"] if probe else "missing"}
    records = [(t, r, e) for t, tag, r, e, *_ in probe["events"] if tag == 255]
    if not records:
        return default
    if any(r not in (-1, 0, 1) or e not in (-1, 0, 1) for _, r, e in records):
        return {**default, "status": "invalid"}

    def assess(values):
        checked = [step for step, value in values if value != -1]
        hit = next((step for step, value in values if value == 1), None)
        return len(checked), (int(hit is not None) if checked else None), hit

    samples, run, start = assess([(t, r) for t, r, _ in records])
    checks, witness, first = assess([(t, e) for t, _, e in records])
    post, effect, later = assess([(t, e) for t, _, e in records if start is not None and t > start])
    return {
        "status": "matched",
        "samples": samples,
        "checks": checks,
        "after_checks": post,
        "run": run,
        "witness": witness,
        "effect": effect,
        "run_at": start,
        "witness_at": first,
        "effect_at": later,
    }
