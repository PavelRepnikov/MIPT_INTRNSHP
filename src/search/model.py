"""Public prompts and a narrow, persistable subset of DeepSeek responses."""

import json
import time

from benchmarks import deepseek
from evaluator.prompts import policy_prompt

from . import _check, program
from .population import FRAME_PROFILE, JAW_PROFILE, OBJECT_PROFILE, PATCH_PROFILES, PEG_PROFILES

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


def request(
    task,
    max_tokens,
    *,
    parent=None,
    content=None,
    instruction="",
    edit=None,
    rejected="",
    repair=False,
    camera_clearance=False,
    placement_entry=False,
    prompt_profile=None,
):
    """Build from public goals, model source and allowlisted scalar feedback only."""
    contract = policy_prompt(task, phase_driver=True, vision=repair)
    if repair:
        contract += (
            "\nKeep the phases independently repairable. In perceive, measure the scene. "
            "In grasp, choose the grip location and orientation, approach, close, lift "
            "and store the relative tool/object transform. In transport, use that "
            "transform to carry the object to a pre-placement pose. In place, finish "
            "the operation. Keep the same memory interface between phases. Use proper "
            "right-handed rotations and allow enough time for large orientation changes."
        )
    if camera_clearance:
        contract += (
            "\nThe peg clearance check includes the wrist camera body as well as both fingers. "
            "The camera projects about 58 mm along tool +X from the tool center. Its center is "
            "about 80 mm behind the fingertips along tool -Z. Consider clearance of the complete "
            "gripper throughout the stroke. Pair object and tool poses measured at the same time. "
            "The object's initial pose can go stale during lift. Use the wrist measurement if "
            "visible to check the attachment before placement. Account for travel and settling "
            "within the action horizon."
        )
    if placement_entry:
        contract += (
            "\nOn a placement failure, placement_entry measures grasp_mm and clearance "
            "immediately before the first place action. stable means two wrist fits agree "
            "there. terminal_hold reports later slippage or occlusion separately. A missing "
            "entry fit gives no vote. The closest target_delta_mm can occur later."
        )
    if prompt_profile in PEG_PROFILES:
        contract += (
            "\nUse any of these public measurements as needed. robot.peg_opening("
            "obs, face, half, square=True) uses the known square cross section "
            "and visible lower edge to refit the opening. It returns the same kind "
            "of 4x4 target or None. face and half come from the reset landmarks. "
            "Landmark values are arrays or None, so check is None explicitly. "
            "The maximum change requested by robot.move is roughly 0.075 radians "
            "per action. Measured motion can lag. Fingers start open. "
            "Design the whole 100-action episode so place gets enough calls to "
            "perform the insertion even when earlier targets are imperfect. "
            "Account for the fact that tick starts over at zero in each function. "
            "Keep the program compact, under 3000 tokens, with minimal commentary."
        )
    if prompt_profile in (FRAME_PROFILE, JAW_PROFILE):
        contract += (
            "\nAudit the geometry of your proposed code before returning it. "
            "Check the observation time of every pose. A reset peg pose is valid "
            "only until the peg moves. Never combine the raised hand with the "
            "peg still on the table to infer a rigid attachment. Use measurements "
            "from the same instant, for example during closure before any lift, "
            "or a simultaneous wrist fit and hand pose. A commanded pose may "
            "differ from the measured pose. Verify your transform convention by "
            "reconstructing the object in table coordinates. robot.track_peg "
            "needs a prediction of the current held pose for its local crop. "
            "Check jaw symmetry against the current wrist orientation and the "
            "available rotation time. Distinguish the center from the leading tip "
            "when testing alignment, approach distance and insertion depth. "
            "State the time and direction of the attachment transform in a brief "
            "code comment where you set it. Choose all movements and timings yourself."
        )
    if prompt_profile == JAW_PROFILE:
        contract += (
            "\nParallel jaws are symmetric. Tool Y can point either way across the "
            "peg. Negating the first two columns of a rotation together leaves the "
            "pinch unchanged. Negating one creates an invalid reflection. Verify "
            "each determinant is +1. At runtime explicitly compare BOTH equivalent "
            "rotations to the measured starting wrist with robot.fk. A half turn "
            "can use more than the entire approach budget. Keep the chosen wrist "
            "frame consistent with the attachment through transport and placement. "
            "Check how long the motions can take before switching phases and what "
            "will happen if the arm lags. Audit the task dimensions too: half[0] "
            "already denotes HALF the peg length. The block thickness equals the "
            "FULL length. Separate the measured hand location from the leading tip "
            "when defining where transport ends and placement starts. The choice "
            "of grasp and actions is yours."
        )
    if prompt_profile == OBJECT_PROFILE:
        contract += (
            "\nAudit the frame, units and timestamp of every pose. Check the origin of "
            "each fitted part and target against the task description. A measurement "
            "from reset can become stale. Infer rigid transforms from observations at "
            "the same instant. Check the gripper axes, shape symmetries and available "
            "time across all cycles. Handle missing views explicitly. Each tick count "
            "restarts at zero. Choose the motion and durations yourself. Keep the four "
            "functions compact, below 3000 tokens total, with minimal commentary."
        )
    parts = [contract]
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
        if edit is not None:
            parts[1] = (
                "Review the parent and consider earlier causes as well as late failures. "
                "Return all four complete definitions, including unchanged functions. "
                "A failed edit costs a full slot. Do not repeat the same program."
            )
            parts += [
                (
                    "The diagnosis is an estimate from RGB-D and joints. first is the first "
                    "failed function or null if uncertain. driver_steps counts actions actually "
                    "executed by each function. phase_budget_exhausted means an earlier phase "
                    "used the remaining time before a later function ran. Reserve enough "
                    "actions for that function. target_delta_mm is the offset of "
                    "the leading feature near the target. For a peg, +X points into the opening. "
                    "nearest_tool_mm is the closest tool position in the pickup object's frame. "
                    "For a peg, jaw_angle_deg is the error aligning the closing axis across its width. "
                    "grasp_mm is the tool in object coordinates, with +X toward the orange end "
                    "of a peg. Negative clearance means penetration. observed_max_mm is the "
                    "best signed clearance over sampled poses. Each offset_mm is a possible "
                    "pinch, with worst_mm the least clearance after choosing an orientation "
                    "in each perturbation. Reachability tests check endpoints only. Never "
                    "hardcode scene coordinates or use trial order."
                ),
                json.dumps(edit["evidence"], allow_nan=False, separators=(",", ":")),
            ]
            if rejected:
                parts.append(
                    "The last attempt was rejected. Start again from this parent. " + rejected[:180]
                )
            phase = edit["allowed"]
            parts.append(
                f"Change only the body of {phase}. Preserve all other functions exactly."
                if phase
                else "You may change any of the four function bodies."
            )
    system = SYSTEM
    if prompt_profile in PATCH_PROFILES and edit and edit["allowed"]:
        # Preserve the same complete evidence, including the parent. The two
        # branch requests still differ only in the final function name.
        system = SYSTEM.replace(
            "Provide exactly these four top-level definitions in a single complete proposal:",
            "The host replaces one function in a program with these four signatures:",
        )
        parts[1] = (
            "Review the complete parent and diagnose the failure. Return a single "
            "replacement function. The host preserves every other byte of the program. "
            "A failed edit costs a full slot. Do not repeat the same function."
        )
        parts[-1] = (
            "Return exactly one full function definition, including its body, "
            f"with signature def {edit['allowed']}(obs, mem, tick, cycle):"
        )
    return {
        "model": MODEL,
        "thinking": {"type": "disabled"},
        "temperature": 0.5,
        "max_tokens": max_tokens,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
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
