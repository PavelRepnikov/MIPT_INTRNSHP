"""Physical rollouts and explicit projection to evidence a coding agent may receive."""

import math
from contextlib import nullcontext

import numpy as np

from evaluator import protocol, recording, robot, sandbox
from evaluator import simulator as sim

from . import probes, program

FAULTS = ("policy_error", "policy_timeout", "invalid_action", "interrupted")
OUTCOMES = (*FAULTS, "success", "terminated", "step_limit", "truncated")
LIMIT = 5.0


def evaluate(env, source, seed, *, probe=False, steps=None):
    task = env.spec.id
    model = robot.OSC if task in sim.OSC_TASKS else robot.MANISKILL
    telemetry = []
    error = {}
    with probes.worker(task, source) if probe else nullcontext(None) as shadow:

        def observe(obs):
            # Directly measured hand state. No progress heuristics or task stages.
            pose = model.fk(obs.qpos)
            telemetry.append(
                [
                    *(round(1000 * float(x)) for x in pose[:3, 3]),
                    round(float(sum(obs.qpos[-2:])) * 1000),
                ]
            )
            if shadow is not None:
                shadow.observe(obs)

        ep = sandbox.run_candidate(
            env,
            source,
            seed=seed,
            max_steps=steps,
            on_frame=observe,
            diagnostics=error,
            policy_timeout_s=LIMIT,
        )
        item = recording.record(ep, sim.metadata(env, False), sandbox.identifier(source), LIMIT)
        item["capture"] = env.capture
        item["fault"] = program.diagnosis(error)
        item["hand"] = telemetry
        item["notes"] = shadow.finish(ep.actions) if shadow is not None else None
        return item


def _thin(values, limit):
    if len(values) <= limit:
        return values
    return [values[round(i * (len(values) - 1) / (limit - 1))] for i in range(limit)]


def _events(observations):
    """Cover new tags first. Include later readings so persistent signals have context."""
    by_tag = {}
    for event in observations:
        if (
            type(event) is not list
            or len(event) != 8
            or type(event[0]) is not int
            or type(event[1]) is not int
            or not 1 <= event[1] <= 255
            or not all(
                type(v) in (float, int) and math.isfinite(v) and abs(v) <= 1024 for v in event[2:]
            )
        ):
            raise ValueError("Malformed model measurement")
        by_tag.setdefault(event[1], []).append(event)
    selected = list(observations)
    if len(selected) > 10:
        selected = []
        for group in _thin(list(by_tag.values()), 8):
            selected.extend(_thin(group, 2))
    rows = []
    for step, tag, *values in _thin(sorted(selected), 10):
        while values and values[-1] == 0:
            values.pop()
        rows.append([step, tag, *(float(f"{v:.6g}") for v in values)])
    return rows


def public(item):
    """Only numeric samples, an enumerated outcome and bounded fault diagnostics.

    No raw info dict, internal IDs, seeds, milestones, layout hashes or text
    from simulator exceptions. Never merge an untrusted sub-dictionary.
    """
    episode = item["episode"]
    outcome = episode["outcome"]
    if outcome not in OUTCOMES:
        raise ValueError("Unknown trajectory outcome")
    if outcome == "interrupted":
        return {"result": outcome, "steps": 0}
    steps = len(episode["actions"])
    hand = item["hand"]
    if len(hand) != steps + 1 or any(
        type(row) is not list
        or len(row) != 4
        or not all(type(v) is int and abs(v) < 10000 for v in row)
        for row in hand
    ):
        raise ValueError("Unexpected hand trajectory")
    data = {"result": outcome, "steps": steps}
    if outcome in FAULTS:
        fault = item["fault"]
        if fault.get("exception") in protocol.EXCEPTIONS:
            data["error"] = fault["exception"]
        if type(fault.get("line")) is int and 0 < fault["line"] <= 24576:
            data["line"] = fault["line"]
    signs = np.sign([a[-1] for a in episode["actions"]]).astype(int).tolist()
    changes = [i for i in range(steps) if i == 0 or signs[i - 1] != signs[i]]
    ends = sorted({0, *_thin(changes, 6), steps})
    data["hand"] = [[i, *hand[i], signs[i] if i < steps else None] for i in ends]
    notes = item["notes"]
    if notes is not None:
        if notes["status"] == "matched":
            data["readings"] = _events(notes["events"])
        else:
            data["readings"] = "unavailable"
    return data
