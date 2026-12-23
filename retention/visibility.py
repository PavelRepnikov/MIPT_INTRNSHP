"""Diagnostic-only channel for a model-defined event during recorded training playback."""

from discovery import closed_loop, collect, movies, probes
from discovery.design import check
from evaluator import recording, sandbox
from evaluator.rollout import Episode

from . import credit

# Executed only by the existing isolated secondary worker. Its output cannot drive physics.
# The observation packet format and the original model source do not change.
CHANNEL = b"""
def trace(*values):
    global __note
    if values and values[0] == 255:
        __note = values
"""


def eligible(job):
    return job["stage"] == "fork" and job["arm"] != "anchor"


def replay(base, job, source, item):
    check(
        eligible(job) and sandbox.identifier(source) == job["policy"], "diagnostic training source"
    )
    ep = Episode(**item["episode"])
    with probes.worker(ep.task, source + CHANNEL) as observer:
        env = movies.Instrumented(collect._env, base / "frames" / job["task"], observer)
        recording.replay(env, ep, item["simulator"])
        log = observer.finish(ep.actions)
    check(all(e[1] == 255 for e in log["events"]), "one diagnostic channel")
    return log


def used(notes):
    return [e for e in (notes or {}).get("events", []) if e[1] == 255]


def compare(job, original, extra):
    now = used(extra)
    steps = [e[0] for e in now]
    check(
        eligible(job)
        and extra["status"] in ("matched", "diverged", "unavailable")
        and now == extra["events"]
        and steps == sorted(set(steps))
        and all(0 <= n < job["steps"] for n in steps)
        and (not now or extra["status"] == "matched"),
        "diagnostic timing",
    )
    paired = bool(original and original["status"] == extra["status"] == "matched")
    before = used(original)
    after = {e[0]: e for e in now}
    differences = sum(after.get(e[0]) != e for e in before) if paired else None
    own, other = (credit.flag({"notes": log}) for log in (original, extra))
    extra_steps = sorted(set(steps) - {e[0] for e in before}) if paired else []
    return {
        **job,
        "original": (original or {}).get("status"),
        "dedicated": extra["status"],
        "paired": int(paired),
        "events": len(before),
        "dedicated_events": len(now),
        "different": differences,
        "new_steps": len(extra_steps) if paired else None,
        "first_new": extra_steps[0] if extra_steps else None,
        "flag": own,
        "dedicated_flag": other,
        "recovered": int(paired and not before and other is not None),
        "changed": int(paired and own is not None and other != own),
        "seconds": extra["seconds"],
    }


def measure(root, job, detail):
    item = closed_loop.original(root / job["unit"], job)
    return compare(job, item["notes"], detail["channel"])
