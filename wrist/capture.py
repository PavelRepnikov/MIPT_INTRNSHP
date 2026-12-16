"""Observe placement at the command boundary, outside the policy's time budget.

This observer lives only in search workers. The generation code sees the new
measurements only through the typed projection in request(). All three arms
have the same cameras, diagnostics and cost of observing them.
"""

import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from collection import pool
from evaluator import simulator as sim
from report import entry_feedback, peg_signal
from search import engine, evaluation
from search.repair.tracking import STAGES, Diagnosis

ARM = "wrist"
PLACE = STAGES.index("place")
FIELD = "wrist_entry"


def encode(entry):
    return {
        "tick": entry.tick,
        "reason": entry.reason,
        "rigid": list(entry.rigid) if entry.rigid is not None else None,
        "wrist": list(entry.wrist) if entry.wrist is not None else None,
    }


def decode(data):
    if type(data) is not dict or set(data) != {"tick", "reason", "rigid", "wrist"}:
        raise ValueError("Unexpected placement fields")

    def pair(values):
        if values is None:
            return None
        if type(values) is not list:
            raise ValueError("Expected a pair of numbers")
        return tuple(values)

    return entry_feedback.Entry(
        data["tick"], data["reason"], pair(data["rigid"]), pair(data["wrist"])
    )


def measure(obs, observer):
    # This two-argument function has no access to the simulator or its info dict.
    sample = peg_signal.measure(obs, observer)
    reason = sample["reason"]
    if reason != "measured":
        return entry_feedback.Entry(observer.tick, reason)
    return entry_feedback.Entry(
        observer.tick,
        reason,
        tuple(sample["rigid"]["offset"]),
        tuple(sample["wrist"]["offset"]),
    )


class PlacementObserver(Diagnosis):
    """The driver reports the phase only when it returns a command.

    The next on_frame confirms that the command actually ran. Before the
    tracker advances, both its state and the retained sensor frame are still
    those from immediately BEFORE that command. Invalid or late actions
    never reach this hook. The last accepted command gets a frame too.
    """

    def __init__(self, task, *, camera, entry):
        if task != sim.PEG or not camera or not entry:
            raise ValueError("Only camera-enabled peg searches can collect entry observations")
        super().__init__(task, camera=camera, entry=entry)
        self.previous = None
        self.sample = None

    def __call__(self, obs):
        if len(self.phases) != self.tick + 1:
            raise ValueError("Command and observation counts differ")
        if self.sample is None and self.phases and self.phases[-1] == PLACE:
            self.sample = measure(self.previous, self)
        super().__call__(obs)
        self.previous = obs if self.sample is None else None

    def finish(self, outcome, monitor):
        report, extras = super().finish(outcome, monitor)
        # evaluation.summarize keeps auxiliary fields OUTSIDE trial["feedback"].
        entry = self.sample or entry_feedback.Entry(None, "no_command")
        return report, {**extras, FIELD: encode(entry)}


def verify_entry(record):
    entry = decode(record["cost"][FIELD])
    phases = record["driver"]
    tick = phases.index(PLACE) if PLACE in phases else None
    if entry.tick != tick or FIELD in record["diagnosis"]:
        raise ValueError("Observation does not describe the first placement command")
    return entry


def _install():
    # ProcessPoolExecutor spawns fresh, stage-specific, trusted evaluator hosts.
    # No class or module in the original study or the parent process is edited.
    if evaluation.Diagnosis is not Diagnosis:
        raise RuntimeError("Unexpected observer in the search process")
    evaluation.Diagnosis = PlacementObserver


class Trials(pool.SceneTrials):
    """Preserve the audited batch reservations and the original evaluation routine."""

    def _start(self, folder, batch, job, source, *, skip_first=False):
        if job.task != sim.PEG or batch["search"] != (self.journal.path.name == "search"):
            raise ValueError("Unexpected trial")
        if batch["search"] and self.pool is None:
            self.backend = "vulkan"
            self.pool = ProcessPoolExecutor(
                max_workers=pool.WIDTH, mp_context=mp.get_context("spawn"), initializer=_install
            )
        return super()._start(folder, batch, job, source, skip_first=skip_first)

    def _check(self, task, scene, policy, record, search):
        super()._check(task, scene, policy, record, search)
        if search:
            verify_entry(record)
        elif FIELD in record.get("cost", {}):
            raise ValueError("Unexpected search feedback on a scoring layout")


def placement(request):
    return request.get("edit", {}).get("allowed") == "place"


def panel(job, history, request):
    edit = request["edit"]
    slot = edit["anchor"]
    if not 1 <= slot <= len(history):
        raise ValueError("Missing placement anchor")
    parent = history[slot - 1]
    if (
        parent["slot"] != slot
        or parent["status"] not in ("evaluated", "failed")
        or len(job.scenes) != 8
        or tuple(t["seed"] for t in parent["trials"]) != job.scenes
    ):
        raise ValueError("Expected one complete parent in the search panel order")
    return [decode(t[FIELD]) for t in parent["trials"]]


def request(root, job, history):
    """Change one paragraph only, including retries against the same immutable anchor."""
    if job.task != sim.PEG or job.condition not in (ARM, "phase", "fresh"):
        raise ValueError("Unexpected task or arm")
    control = replace(job, condition="phase") if job.condition == ARM else job
    base = engine._request(root, control, history)
    if job.condition != ARM or not placement(base):
        return base
    entries = panel(job, history, base)
    return {**base, "body": entry_feedback.prototype(base["body"], entries)}
