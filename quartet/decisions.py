"""Only earlier-stage data can enter allocation and deployment decisions."""

from itertools import batched, product

import numpy as np

from search import logs
from study import design, workflow
from wrist import allocate, plan_search

from . import protocol

UNITS = 144
METHODS = ("rule", "matched", "fresh", "wrist", "other_rule", "other_matched")


def founders(root, identity, seal, searches):
    """Prove what was shared, then read the public observer on the two executions."""
    plan = identity["plan"]
    jobs = {(j.repetition, j.condition): j for j in design.jobs(plan)}
    choices = []
    for group in plan["groups"]:
        rep = group["repetition"]
        first = group["order"][0]
        views = {}
        for arm in protocol.ARMS:
            job = jobs[rep, arm]
            rows = searches[job.key]["proposals"]
            if [r["slot"] for r in rows] != list(range(1, job.slots + 1)):
                raise ValueError("Incomplete search")
            for row in rows:
                parent = jobs[rep, first].key if arm != first and row["slot"] <= 3 else None
                if row["shared_from"] != parent or (row["origin"] == "shared") != bool(parent):
                    raise ValueError("Share only the three initial replies within a pair")
            views[arm] = allocate._founders(root, job)
        choices.append(
            {
                **allocate.pair(rep, "wrist", views["wrist"], views["fresh"]),
                "seed": group["seed"],
                "group": group["block"],
                "first": first,
                "views": views,
            }
        )
    return {"registration": identity["registration"], "search": seal, "choices": choices}


def assignments(bits):
    return [b for b in product((0, 1), repeat=4) if sum(b) == sum(bits)]


def winners(scores, bits):
    """Positions in [E1,W1,...,E4,W4]. Empty programs compete only if all four are empty."""
    active = [2 * i + b for i, b in enumerate(bits)]
    best = max(scores[i] for i in active)
    return active, [i for i in active if scores[i] == best]


def probabilities(scores, options):
    """One unit of deployment probability, four units of search probability."""
    entered, deployed = [0] * 8, [0] * 8
    for bits in options:
        members, top = winners(scores, bits)
        share, rem = divmod(UNITS, len(options) * len(top))
        if rem or not share:
            raise ValueError("Inexact assignment probability")
        for i in members:
            entered[i] += UNITS // len(options)
        for i in top:
            deployed[i] += share
    if sum(entered) != 4 * UNITS or sum(deployed) != UNITS:
        raise ValueError("Incorrect probability mass")
    return {"assignments": [list(b) for b in options], "entered": entered, "deployed": deployed}


def weights(scores, rule, other):
    if (
        len(scores) != 8
        or any(type(s) is not int or s < -1 for s in scores)
        or any(len(b) != 4 or not set(b) <= {0, 1} for b in (rule, other))
    ):
        raise ValueError("Expected scores and assignments for four pairs")
    options = {
        "rule": [rule],
        "matched": assignments(rule),
        "fresh": [[0] * 4],
        "wrist": [[1] * 4],
        "other_rule": [other],
        "other_matched": assignments(other),
    }
    result = {k: probabilities(scores, choices) for k, choices in options.items()}
    # Independently enumerate all 16 assignments using the original planning code.
    for bits, keys in (
        (rule, ("rule", "matched", "fresh")),
        (other, ("other_rule", "other_matched", "fresh")),
        ([1] * 4, ("wrist", "wrist", "fresh")),
    ):
        expected = plan_search.decisions(np.array(scores).reshape(1, 4, 2), np.array([bits], bool))
        for key, matrix in zip(keys, expected, strict=True):
            if result[key]["deployed"] != matrix.ravel().tolist():
                raise ValueError("Disagreement with the planning algorithm")
    return result


def selection(plan, allocation, commitment, receipt, validation):
    """Bind the frozen winners and exact deployment probabilities to both earlier seals."""
    jobs = {(j.repetition, j.condition): j.key for j in design.jobs(plan)}
    groups = []
    for index, four in enumerate(batched(allocation["choices"], 4), 1):
        if len(four) != 4 or any(row["group"] != index for row in four):
            raise ValueError("Missing or reordered quartet")
        keys = [jobs[r["rep"], arm] for r in four for arm in protocol.ARMS]
        scores = []
        for key in keys:
            chosen = receipt["programs"][key]
            curve = validation[key]["curve"]
            if chosen != workflow.choose(curve):
                raise ValueError("Invalid selection")
            if chosen["policy"] is None:
                scores.append(-1)
            else:
                (point,) = [r for r in curve if r["checkpoint"] == chosen["checkpoint"]]
                scores.append(point["wins"])
        rule, other = ([int(r[k] == "wrist") for r in four] for k in ("choice", "other_view"))
        groups.append(
            {
                "group": index,
                "jobs": keys,
                "scores": scores,
                "methods": weights(scores, rule, other),
            }
        )
    if len(groups) != plan["quartets"] or len(jobs) != len(groups) * 8:
        raise ValueError("Incomplete deployment distribution")
    return {
        "receipt": receipt,
        "allocation_sha256": logs.digest(allocation),
        "allocation_commit": commitment,
        "unit_denominator": UNITS,
        "groups": groups,
    }
