"""An offline, fixed-parent experiment on the generated Step 6 peg controller."""

from hashlib import sha256
from itertools import product
from pathlib import Path

from . import program
from .repair import clearance

ATTACHMENT = ("postlift", "closure")
INSERTION = ("direct", "ramp")
HOUSING = ("fixed", "housing")
METHODS = (*ATTACHMENT, *INSERTION, *HOUSING)
GRID = tuple(product((0.55, 0.30), ("above", "center"), (0.5, 0.0)))
INSERTION_GRID = tuple(product((0.30, 0.15), ("none", "calibrated"), (0, 8)))
HOUSING_GRID = tuple(product((False, True), ("none", "calibrated"), (0.0, -0.10)))
TRANSCRIPT = Path(__file__).resolve().parents[1] / "benchmarks/repair/unrestricted.json"
SOURCE = "97c8b1a6adc76c9308beb6f92012e0fba78948108d33707065bd0ee339ffaef7"
PARENT = "candidate:b31bab700325fb52ff397a3b5b71053a88e8a930b1959a5f657054a6f6383cc7"


def pair(methods):
    methods = set(methods)
    for group in (ATTACHMENT, INSERTION, HOUSING):
        if methods == set(group):
            return group
    raise ValueError("Choose a registered pair of local methods")


def operator(method):
    if method in HOUSING:
        return "local-housing-v1"
    return "local-insertion-v1" if method in INSERTION else "local-attachment-v1"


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
    if method in HOUSING:
        refit, shift, setback = HOUSING_GRID[slot - 1]
        return {
            "parent": PARENT,
            "grip_rule": method,
            "refit": refit,
            "correction": shift,
            "setback_fraction": setback,
        }
    if method in INSERTION:
        fraction, shift, wait = INSERTION_GRID[slot - 1]
        return {
            "parent": PARENT,
            "approach": method,
            "grip_fraction": fraction,
            "correction": shift,
            "extra_steps": wait,
        }
    fraction, height, setback = GRID[slot - 1]
    return {
        "parent": PARENT,
        "measurement": method,
        "grip_fraction": fraction,
        "grip_height": height,
        "setback_fraction": setback,
    }


def _attachment(params):
    edits = {
        "grasp_x = -hl * 0.55": f"grasp_x = -hl * {params['grip_fraction']}",
        "(hl * 0.5)": f"(hl * {params['setback_fraction']})",
    }
    if params["grip_height"] == "center":
        edits["pose0[2, 3] + hw2 + 0.004"] = "pose0[2, 3]"
    if params["measurement"] == "closure":
        # The last close command precedes any lift action. Cache an actual sensor
        # measurement on each close tick, with no change to the command stream.
        edits["        act = robot.gripper(robot.CLOSE)"] = (
            "        act = robot.gripper(robot.CLOSE)\n        mem['closure_pose'] = robot.fk(q)"
        )
        edits["tool_now = robot.fk(q)"] = "tool_now = mem['closure_pose']"
    return edits


def _insertion(params):
    # Continue from the existing closure variant with zero final setback.
    edits = _attachment({**settings("closure", 8), "grip_fraction": params["grip_fraction"]})
    if params["correction"] == "calibrated":
        anchor = "np.array(lm['target'], dtype=float)"
        edits[anchor] = (
            anchor + "\n"
            "            if mem['target'] is not None:\n"
            "                mem['target'][:3, 3] += mem['target'][:3, :3] @ np.array([0., -.002, .004])"
        )
    if params["extra_steps"]:
        trigger = "tick - mem['trans_t0'] >= "
        edits[trigger + "12"] = trigger + str(12 + params["extra_steps"])
    if params["approach"] == "ramp":
        direct = "act = robot.move(q, tool_final, R_tool, grip=robot.CLOSE)"
        edits[direct] = (
            "alpha = min(1.0, (tick + 1) / 12.0)\n"
            "        waypoint = (1 - alpha) * mem['tool_pre'] + alpha * tool_final\n"
            "        act = robot.move(q, waypoint, R_tool, grip=robot.CLOSE)"
        )
    return edits


def _housing(params):
    edits = _insertion({**settings("ramp", 2), "correction": params["correction"]})
    edits["(hl * 0.5)"] = f"(hl * {params['setback_fraction']})"
    if params["grip_rule"] == "housing":
        edits["grasp_x = -hl * 0.55"] = f"grasp_x = -min(hl * 0.8, {clearance.camera_offset()})"
    if params["refit"]:
        # Recompute object-in-tool from a single public wrist view. Keep the
        # closure estimate if visibility is inadequate. No simulator state.
        original = "        act = robot.move(q, tool_pre, R_tool, grip=robot.CLOSE)"
        edits[original] = (
            """        if tick - mem['trans_t0'] == 13:
            tool = robot.fk(q)
            rel = np.linalg.inv(mem['closure_pose']) @ mem['peg_pose0']
            measured = robot.track_peg(obs, tool @ rel, mem['peg_half'])
            if measured is not None:
                refit = np.linalg.inv(tool) @ measured
                mem['rel_R'] = refit[:3, :3]
                mem['rel_t'] = refit[:3, 3]
                R_tool = mem['pre_R'] @ mem['rel_R'].T
                tool_pre = mem['pre_pos'] - R_tool @ mem['rel_t']
                mem['R_tool_trans'] = R_tool
                mem['tool_pre'] = tool_pre
"""
            + original
        )
    return edits


def proposal(method, slot):
    """Apply the registered factorial edits and record their inputs separately from LLM calls."""
    params = settings(method, slot)
    source = original()
    if method in HOUSING:
        edits = _housing(params)
    elif method in INSERTION:
        edits = _insertion(params)
    else:
        edits = _attachment(params)
    for old, new in edits.items():
        if source.count(old) != 1:
            raise ValueError("Expected a single match for the registered variation")
        source = source.replace(old, new)
    request = {"slot": slot, "operation": "vary", "parent": None, "body": params}
    generation = {
        "model": operator(method),
        "source": source,
        "input_tokens": 0,
        "output_tokens": 0,
        "seconds": 0.0,
        "finish_reason": "stop",
    }
    return request, generation
