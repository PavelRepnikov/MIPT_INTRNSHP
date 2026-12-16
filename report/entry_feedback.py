"""An offline prototype using only pre-placement estimates from the robot.

The public interface has no scene, evaluator pose, reward or action fields. There
is no client or simulator here. A missing fit carries a reason instead of a zero.
"""

import math
from dataclasses import dataclass
from statistics import median

MISSING = {
    "no_command",
    "no_grip",
    "unverified_transport",
    "width_changed",
    "missing_opening",
    "occluded",
}
SIGNATURE = "def place(obs, mem, tick, cycle):"
type Offset = tuple[float, float]


def _check(offset):
    if (
        type(offset) is not tuple
        or len(offset) != 2
        or any(type(x) not in (int, float) or not math.isfinite(x) or abs(x) > 5000 for x in offset)
    ):
        raise ValueError("Expected two finite millimeter offsets in the workspace")


@dataclass(frozen=True)
class Entry:
    tick: int | None
    reason: str
    rigid: Offset | None = None
    wrist: Offset | None = None

    def __post_init__(self):
        if type(self.reason) is not str or self.reason not in MISSING | {"measured"}:
            raise ValueError("Unknown observation status")
        if self.reason == "no_command":
            if self.tick is not None:
                raise ValueError("No entry tick without a placement command")
        elif type(self.tick) is not int or not 0 <= self.tick < 100:
            raise ValueError("Unknown placement tick")
        if self.reason == "measured":
            _check(self.rigid)
            _check(self.wrist)
        elif self.rigid is not None or self.wrist is not None:
            raise ValueError("A missing observation cannot contain a measurement")

    def change(self) -> Offset | None:
        if self.wrist is None:
            return None
        return tuple(v - u for u, v in zip(self.rigid, self.wrist, strict=True))


def _panel(entries):
    if len(entries) != 8 or not all(type(v) is Entry for v in entries):
        raise ValueError("Use the eight public placement observations of one parent")


def text(entries):
    """Report signed discrepancies. Leave the choice of motion to the coding agent."""
    _panel(entries)
    trials = []
    for entry in entries:
        d = entry.change()
        tick = "-" if entry.tick is None else str(entry.tick)
        if d is not None:
            value = " ".join(f"{z:+.1f}" if abs(z) >= 0.05 else "0.0" for z in d)
        else:
            value = entry.reason
        trials.append(f"[{tick} {value}]")
    return (
        "Before the first placement command, in the previous trial order, "
        "each bracket gives [elapsed steps, change in Y, change in Z] or a missing reason. "
        "Signed changes in mm are the peg tip from the wrist image minus the tip from "
        "the pickup grip assumed rigid, along the measured opening's Y and Z axes. "
        "Both are estimates. A difference is not a target or a command. " + " ".join(trials)
    )


def predict(entries):
    """Calibrate each start using only other measurable layouts of the same parent."""
    _panel(entries)
    result = []
    for i, current in enumerate(entries):
        training = [v.change() for j, v in enumerate(entries) if i != j and v.wrist is not None]
        if current.wrist is None or not training:
            result.append(None)
            continue
        corrected = tuple(x + median(d[k] for d in training) for k, x in enumerate(current.rigid))
        result.append(
            {
                "other": len(training),
                "rigid": current.rigid,
                "constant": corrected,
                "wrist": current.wrist,
            }
        )
    return result


def prototype(body, entries):
    """Make a copy of the archived request, for local byte accounting only."""
    system, user = body["messages"]
    prefix, sep, instruction = user["content"].rpartition("\n\n")
    if (
        system["role"] != "system"
        or user["role"] != "user"
        or not prefix
        or not sep
        or not instruction.endswith(SIGNATURE)
    ):
        raise ValueError("Expected an original peg placement mutation")
    new_user = {**user, "content": sep.join((prefix, text(entries), instruction))}
    return {**body, "messages": [dict(system), new_user]}
