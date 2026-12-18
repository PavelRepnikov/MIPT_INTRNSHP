"""Assemble a validated, single-function change behind an immutable first-frame check."""

from evaluator.protocol import MAX_SOURCE
from search import program

# One dispatch before the first action. The existing driver increments tick or
# advances the phase every time. A return to perception increments cycle.
SWITCH = """    global _phases
    if _cycle == 0 and _phase == 0 and _tick == 0:
        estimates = robot.landmarks(obs, 'peg')
        if estimates is None or estimates.get('target') is None:
            _phases = (_when_missing, grasp, transport, place)
"""
POINT = "    action, done = _phases[_phase](obs, _memory, _tick, _cycle)\n"
if program.DRIVER.count(POINT) != 1:
    raise RuntimeError("The controller driver has changed")
DRIVER = program.DRIVER.replace(POINT, SWITCH + POINT).encode()


def definition(candidate, name="perceive"):
    span = candidate.phases[name]
    rows = program.definitions(candidate.source).splitlines(keepends=True)
    return b"".join(rows[span["start"] - 1 : span["end"]])


def restrict(parent: bytes, child: program.Program) -> bytes:
    """Check byte-level provenance as well as AST identity before combining definitions.

    Neither the parent nor the proposed code runs in this process. The proposal
    appears first, is bound once, then the original functions bind their usual
    names. Only the trusted driver assigns a different first function.
    """
    raw = program.definitions(parent)
    old = program.validate(raw.decode())
    if old.source != parent:
        raise ValueError("Noncanonical original")
    changed = program.validate(
        program.definitions(child.source).decode(), anchor=parent, allowed="perceive"
    )
    if changed.source != child.source or changed.identity != child.identity:
        raise ValueError("Change outside the perception function")
    if any(definition(old, k) != definition(changed, k) for k in ("grasp", "transport", "place")):
        raise ValueError("Edited motion function")
    part = definition(changed)
    # Rebuild from the extracted definition alone. No top-level text from the reply
    # can reach the assembled source beyond these parsed lines.
    only = proposal(parent, part.decode())
    if only.source != changed.source:
        raise ValueError("Unexpected content outside perception")
    combined = part + b"\n_when_missing = perceive\n\n" + raw + DRIVER
    if len(combined) > MAX_SOURCE:
        raise ValueError("Combined source exceeds the worker limit")
    return combined


def proposal(parent: bytes, reply: str) -> program.Program:
    form = program.validate(reply, anchor=parent, allowed="perceive", single=True)
    # Ignore blank lines or comments outside the definition. Retain the exact
    # parsed bytes used for both the open program and its guarded twin.
    clean = program.validate(
        definition(form).decode(), anchor=parent, allowed="perceive", single=True
    )
    if clean.identity != form.identity:
        raise ValueError("Unstable single-function change")
    return clean
