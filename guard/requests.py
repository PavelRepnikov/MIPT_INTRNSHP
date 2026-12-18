"""Make a matched pair of perception-only requests from public diagnostic evidence."""

import copy
import json

from evaluator import simulator as sim
from recovery import feedback
from search import model, program
from search.repair import rules
from study import design

from . import planning
from .scoring import WIN, require

INSTRUCTION = (
    "Repair the cause of the exception while preserving each demonstrated insertion. "
    "A repair is eligible only if it reduces execution faults and keeps every existing "
    "insertion on the same starts. Native insertion remains the goal. The other three "
    "functions and their memory conventions are fixed. Choose your own perception strategy. "
    "Initially missing means robot.landmarks(obs, 'peg') had no default target on the "
    "first RGB-D frame. That condition is fixed for the episode, including further cycles. "
)
SCOPE = {
    "open": "Your replacement for perceive runs on every episode, including those with an initially missing target. The original perception function will not be used.",
    "focused": "Your replacement for perceive runs only on episodes with an initially missing target. On all other episodes the host keeps the original perception function.",
}


def eligibility(trials, source, readings, scene):
    if len(trials) != 8:
        return "incomplete"
    require(
        len({t["seed"] for t in trials}) == 8 and scene in {t["seed"] for t in trials},
        "nominated start",
    )
    if not any(t["seed"] == scene and t["feedback"]["outcome"] == WIN for t in trials):
        return "win_not_reproduced"
    for row in feedback.contexts(trials, source, readings):
        if row["fault"] and not row["initial"]["target"]:
            return "eligible"
    return "no_qualifying_error"


def bodies(trials, source, readings):
    require(feedback.eligible(trials, source), "line in generated source")
    for t in trials:
        fb = t["feedback"]
        require(
            fb.keys() <= feedback.PUBLIC and fb.get("fault", {}).keys() <= {"line", "exception"},
            "public feedback fields",
        )
    parent = {
        "status": "evaluated",
        "diagnostic": "",
        "successes": sum(t["feedback"]["outcome"] == WIN for t in trials),
        "trials": [{"feedback": t["feedback"]} for t in trials],
    }
    require(parent["successes"] > 0, "demonstrated insertion")
    common = model.request(
        sim.PEG,
        design.MAX_TOKENS,
        parent=parent,
        content=program.definitions(source).decode(),
        edit={"allowed": "perceive", "evidence": rules.review(trials)},
        **feedback.OPTIONS,
    )
    extra = feedback.contexts(trials, source, readings)
    text = common["messages"][-1]["content"] + "\n\n" + feedback.HEADER + "\n"
    text += json.dumps(extra, separators=(",", ":"), allow_nan=False) + "\n\n" + INSTRUCTION
    result = {}
    for arm in planning.ARMS:
        body = copy.deepcopy(common)
        body["messages"][-1]["content"] = text + SCOPE[arm]
        result[arm] = body
    return result
