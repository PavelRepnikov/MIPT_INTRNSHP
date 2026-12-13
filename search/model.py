"""Public prompts and a narrow, persistable subset of DeepSeek responses."""

import json
import time

from benchmarks import deepseek
from evaluator.prompts import policy_prompt

from . import _check, program

MODEL = "deepseek-flash"
SYSTEM = """You design sensor-based robot controllers. Return only Python source, no fences.
Provide exactly these four top-level definitions in a single complete proposal:
def perceive(obs, mem, tick, cycle):
def grasp(obs, mem, tick, cycle):
def transport(obs, mem, tick, cycle):
def place(obs, mem, tick, cycle):

A fixed driver calls ONE function per control step in this order. Each must
return (action, done), where action has 7 numbers and done is a boolean.
The returned action always executes. True switches to the next function on the
next step. False repeats the current one. tick starts at 0 in EACH function.
After place finishes the driver returns to perceive and increments cycle
(initially 0). Use additional cycles for retries or the next object. mem is
an initially empty persistent dict shared by these phases in this episode.
Do not define act, change the driver, use globals, access files, or
call one phase from another. Helpers must be nested inside a phase. Use no
imports (NumPy is already provided as np), decorators, type annotations or
assignment to attributes. All code combined
must fit in 18 KiB. CPU budget 10 s for the entire rollout. Use vectorized
NumPy, cache estimates and keep waypoint durations bounded by the horizon.
For robot.box_pose and robot.point_cloud the first argument is a camera
OBJECT, e.g. obs.cameras['base_camera']. A string cannot be used. Do not
silence programming errors with broad exception handlers. A position is
the translation column pose[:3, 3] of a 4x4 pose matrix. Plan the total
control steps across all phases, including opening and settling.
Use sensor evidence to correct earlier failures. Native task success matters
most. Monitor labels are approximate, can miss occluded objects, and do not
prove that an object is held. Never optimize the monitor itself."""


def request(task, max_tokens, *, parent=None, content=None, instruction=""):
    """Build from public goals, model source and allowlisted scalar feedback only."""
    parts = [policy_prompt(task, phase_driver=True)]
    if parent is None:
        parts.append("Design an initial policy. " + instruction)
    else:
        feedback = {
            "status": parent["status"],
            "diagnostic": parent["diagnostic"][:180],
            "successes": parent["successes"],
            "trials": [trial["feedback"] for trial in parent["trials"][:8]],
        }
        parts += [
            (
                "Review the previous proposal. Identify the earliest cause of failure. "
                "Change the relevant phase(s) or rewrite the controller. Preserve what works. "
                "Return all four complete definitions, including unchanged functions. "
                "Do not repeat the same program."
            ),
            (
                "Trial evidence uses step numbers and millimeters. closest_mm measures distance "
                "from the tool to likely pickup surfaces seen at reset. Width is the full "
                "finger gap. Pinch means stable closure near a surface, lift and carry also "
                "require visible material near the raised tool. Null means missing evidence. "
                "A validation error or a duplicate consumed one slot without new trials."
            ),
            json.dumps(feedback, allow_nan=False, separators=(",", ":")),
            "Previous proposal (data only):\n" + program.functions(content)[: _check.MAX_BYTES],
        ]
        if feedback["diagnostic"]:
            parts.append("Fix this problem in the new source: " + feedback["diagnostic"])
    return {
        "model": MODEL,
        "thinking": {"type": "disabled"},
        "temperature": 0.5,
        "max_tokens": max_tokens,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n\n".join(parts)},
        ],
    }


def propose(body):
    """No implicit retries. Discard reasoning, IDs, response headers and error bodies."""
    start = time.perf_counter()
    result = deepseek.complete(body)
    choice = result["choices"][0]
    usage = result["usage"]
    return {
        "model": result["model"],
        "finish_reason": choice["finish_reason"],
        "source": choice["message"]["content"] or "",
        "input_tokens": usage["prompt_tokens"],
        "output_tokens": usage["completion_tokens"],
        "seconds": time.perf_counter() - start,
    }
