"""Small, fixed DeepSeek requests. Responses supply choices, never executable text."""

import json
from dataclasses import asdict

from search import model

from .policy import BOUNDS, START, Recipe, require

TOKEN_CAP = 640
FOCI = (
    "Explore clearance for short and long pegs without losing grip stability.",
    "Explore approach timing and reserving time for a second correction.",
    "Explore compensation for grasp slip and the quality of late visual measurements.",
)
REFINE = (
    "Improve the best policy conservatively. Find a small adjustment to correct a likely miss.",
    "Recombine strengths of different high-performing programs across all three stages.",
    "Find a different geometry-dependent grip and re-alignment combination.",
    "Look for a faster approach that leaves room for both visual alignment and recovery.",
)
SYSTEM = """You propose one complete sensor-based strategy for a Panda in a simulated peg insertion task.
Reply only with one JSON object. Its two keys are "idea" (one short sentence explaining the
physical hypothesis) and "policy" (an object containing exactly the supplied integer fields).
All distances below are in millimeters unless marked otherwise. Do not write Python."""
TASK = """The peg is 170 to 250 mm long, 30 to 50 mm thick. Insert its orange end horizontally
into a square hole with 3 mm clearance per side. The tip must reach roughly half the peg length
inside. Layout, orientation and dimensions vary. Optimize completed insertions on new layouts.
You control a parameterized Python program. Its vision system estimates the pickup, dimensions,
opening, and orientation from calibrated depth and color. The grip at closure predicts the
held peg. The tool descends from above. Its wrist camera housing can project about 58 mm
past the pinch toward the hole. Excessive leverage can cause slip.
- grasp: rear_pct is percent of the measured half length toward the rear white end from center.
  Use at least floor_mm offset, capped at 80% of half length. height10 is vertical grip
  bias in tenths of a mm from the peg center, positive up.
- approach: position the peg tip gap_mm before the opening, going first via_mm above that pose.
  Spend carry commands going high and settle commands descending and settling. Then drive on
  a linear ramp of ramp commands. extra_mm is how far the peg CENTER targets past the front
  face, positive inward. About 47 + carry + settle + ramp commands to reach the final target.
  The episode ends on insertion or at 100 commands. Account for lag.
- align: looks=0 keeps the closure estimate. looks=1 refits the peg-to-hand transform from
  wrist RGB-D with lead commands still available for settling at approach. looks=2 also
  remeasures with 2 commands left. Invalid fits keep the last estimate. side10 and up10
  correct the opening target laterally and vertically in tenths of a mm. Positive up10 raises it.
A fixed fallback can realign and drive again after a five-command camera stall detected by
command 80. Avoid depending on the fallback. No partial credit for merely reaching the opening.
Prior development: in a separate single-program test, a clearance grip and a wrist refit
worked well together even though either alone had zero successes. Gripping farther back is
not uniformly better. Pick one coherent strategy. Numerical evolution will refine the values."""


def request(index, results=None):
    """The two paid search conditions share each exact response, including failures."""
    prompt = [
        TASK,
        "Inclusive integer bounds (min,max): "
        + json.dumps({k: v[:2] for k, v in BOUNDS.items()}, separators=(",", ":")),
    ]
    if results is None:
        prompt.extend(
            [
                "Current starting point: " + json.dumps(asdict(START), separators=(",", ":")),
                "Propose a new strategy. " + FOCI[index],
            ]
        )
    else:
        # Only aggregate counts and O(1) parameters, no policy source or episode contents.
        public = [
            {
                "policy": row["recipe"],
                "wins": row["wins"],
                "starts": row["starts"],
                "commands_on_wins": row["win_steps"],
            }
            for row in results
        ]
        prompt.extend(
            [
                "Measured on one common panel. Some entries may coincide. "
                + json.dumps(public, separators=(",", ":"), allow_nan=False),
                "Propose a different strategy. " + REFINE[index],
            ]
        )
    return {
        "model": model.MODEL,
        "temperature": 0.9,
        "thinking": {"type": "disabled"},
        "max_tokens": TOKEN_CAP,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n\n".join(prompt)},
        ],
    }


def _unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate model field")
    return result


def decode(answer):
    """Use a strict schema. A malformed reply costs a slot with no second call."""
    if answer is None:
        return None, "missing"
    if answer["finish_reason"] != "stop":
        return None, "incomplete"
    raw = answer["source"].strip()
    if raw.startswith("```json\n") and raw.endswith("```"):
        raw = raw[8:-3].strip()
    try:
        require(len(raw.encode()) <= 8192, "reply length")
        data = json.loads(raw, object_pairs_hook=_unique)
        require(isinstance(data, dict) and set(data) == {"idea", "policy"}, "reply")
        idea, values = data["idea"], data["policy"]
        require(type(idea) is str and 0 < len(idea.strip()) <= 500, "idea")
        require(isinstance(values, dict) and values.keys() == BOUNDS.keys(), "policy fields")
        return Recipe(**values).effective(), "parsed"
    except (ValueError, RecursionError, OverflowError):
        return None, "invalid"
