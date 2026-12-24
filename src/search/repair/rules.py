"""Choose an edit from matched, sensor-diagnosed trial outcomes."""

import random

from search._check import PHASES

# The published Step 6 control ledgers and transcripts have exactly these arms.
CONDITIONS = ("unrestricted", "phase", "clearance")
METHODS = (*CONDITIONS, "random")
NUMERIC_METHODS = (*METHODS, "adaptive")
RANDOMIZED = ("random", "adaptive")


def review(trials):
    """Report the same evidence in every condition. One vote per configuration."""
    reached = dict.fromkeys(PHASES, 0)
    failures = dict.fromkeys(PHASES, 0)
    objects = {}
    votes = unknown = 0
    seen = set()
    for trial in trials:
        seed = trial["seed"]
        if seed in seen:
            raise ValueError("Repeated configuration in the parent evidence")
        seen.add(seed)
        feedback = trial["feedback"]
        evidence = feedback["diagnosis"]
        prior = evidence.get("previous")
        phases = set(evidence["reached"])
        if prior:
            phases.update(prior["reached"])
        for phase in phases:
            reached[phase] += 1
        for item in (prior, evidence):
            if item and item.get("object") in ("frame", "wrench", "insert", "cap"):
                totals = objects.setdefault(
                    item["object"],
                    {
                        "reached": dict.fromkeys(PHASES, 0),
                        "first_failures": dict.fromkeys(PHASES, 0),
                    },
                )
                for phase in item["reached"]:
                    totals["reached"][phase] += 1
                if item.get("first") is not None and feedback["outcome"] != "success":
                    totals["first_failures"][item["first"]] += 1
        if feedback["outcome"] == "success":
            continue
        first = evidence["first"]
        if first is None:
            unknown += 1
            continue
        failures[first] += 1
        if (
            first == "place"
            and evidence.get("stable")
            and evidence.get("clearance", {}).get("result") == "redirect"
        ):
            votes += 1
    selected = next((p for p in PHASES if failures[p] >= 2), None)
    return {
        "reached": reached,
        **({"objects": objects} if objects else {}),
        "first_failures": failures,
        "uncertain": unknown,
        "phase": selected,
        "grasp_votes": votes,
        "redirect": selected == "place" and votes >= 2 and 2 * votes > failures["place"],
    }


def permission(condition, evidence):
    if condition not in CONDITIONS:
        raise ValueError("Unknown repair condition")
    if condition == "unrestricted":
        return None
    if condition == "clearance" and evidence["redirect"]:
        return "grasp"
    return evidence["phase"]


def random_draw(config, slot):
    """Keep the coin toss independent of geometry, parent choice and global RNG state."""
    return random.Random(f"redirect/{config.task}/{config.seed}/{slot}").random()


def uses_coin(condition, parent_successes):
    """The adaptive numerical arm explores only when this parent already works somewhere."""
    if condition != "adaptive":
        return condition == "random"
    if type(parent_successes) is not int or parent_successes < 0:
        raise ValueError("Adaptive edits need the selected parent's native successes")
    return parent_successes > 0


def allowed(config, evidence, slot, *, parent_successes=None):
    """Select a fresh edit. A retry reuses its previous permission."""
    if not uses_coin(config.condition, parent_successes):
        condition = "clearance" if config.condition == "adaptive" else config.condition
        return permission(condition, evidence)
    if evidence["phase"] == "place" and random_draw(config, slot) < config.redirect_probability:
        return "grasp"
    return evidence["phase"]
