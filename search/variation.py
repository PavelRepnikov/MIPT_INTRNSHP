"""An offline, fixed-parent experiment on the generated Step 6 peg controller."""

from hashlib import sha256
from itertools import product
from pathlib import Path

from . import program

METHODS = ("postlift", "closure")
GRID = tuple(product((0.55, 0.30), ("above", "center"), (0.5, 0.0)))
TRANSCRIPT = Path(__file__).resolve().parents[1] / "benchmarks/repair/unrestricted.json"
SOURCE = "97c8b1a6adc76c9308beb6f92012e0fba78948108d33707065bd0ee339ffaef7"
PARENT = "candidate:b31bab700325fb52ff397a3b5b71053a88e8a930b1959a5f657054a6f6383cc7"


def original():
    """Only specialize this exact generated source. Never execute it in the parent."""
    from . import logs

    row = logs.read(TRANSCRIPT)["turns"][2]
    text = program.functions(row["generation"]["source"])
    if sha256(text.encode()).hexdigest() != SOURCE or row["decision"]["policy"] != PARENT:
        raise ValueError("The fixed Step 6 parent changed")
    return text


def settings(method, slot):
    if method not in METHODS or not 1 <= slot <= len(GRID):
        raise ValueError("Unknown local variant")
    fraction, height, setback = GRID[slot - 1]
    return {
        "parent": PARENT,
        "measurement": method,
        "grip_fraction": fraction,
        "grip_height": height,
        "setback_fraction": setback,
    }


def proposal(method, slot):
    """Apply the registered factorial edits and record their inputs separately from LLM calls."""
    params = settings(method, slot)
    source = original()
    edits = {
        "grasp_x = -hl * 0.55": f"grasp_x = -hl * {params['grip_fraction']}",
        "(hl * 0.5)": f"(hl * {params['setback_fraction']})",
    }
    if params["grip_height"] == "center":
        edits["pose0[2, 3] + hw2 + 0.004"] = "pose0[2, 3]"
    if method == "closure":
        # The last close command precedes any lift action. Cache an actual sensor
        # measurement on each close tick, with no change to the command stream.
        edits["        act = robot.gripper(robot.CLOSE)"] = (
            "        act = robot.gripper(robot.CLOSE)\n        mem['closure_pose'] = robot.fk(q)"
        )
        edits["tool_now = robot.fk(q)"] = "tool_now = mem['closure_pose']"
    for old, new in edits.items():
        if source.count(old) != 1:
            raise ValueError("Expected a single match for the registered variation")
        source = source.replace(old, new)
    request = {"slot": slot, "operation": "vary", "parent": None, "body": params}
    generation = {
        "model": "local-attachment-v1",
        "source": source,
        "input_tokens": 0,
        "output_tokens": 0,
        "seconds": 0.0,
        "finish_reason": "stop",
    }
    return request, generation
