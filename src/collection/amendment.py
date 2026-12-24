"""Amendment 1. Preserve distinct runtime-censored trials of a shared program.

This is the registered search loop with exactly one changed line, checked by test.
No score, diagnostic, time limit, parent, request, fingerprint or journal entry
is normalized. The first different decision separates the two history chains.
"""

import json
import sys
from contextlib import contextmanager

from evaluator import sandbox
from experiments.analysis import _mutations
from report.replay import fingerprint as trajectory
from search import engine, logs, population
from search.repair.rules import random_draw
from study import design, searches
from study.searches import _leader, _reply

# A policy can hit the fixed process CPU limit after different numbers of
# actions. policy_s measures pipe + policy wall time, not the kernel's CPU clock.
# This proxy is intentionally narrow. An exception in candidate code is not
# a time limit. No adjustment of actual limits or recorded failures is made.
_VARIABLE = {
    "behavior",
    "trials",
    "ik_calls",
    "progress",
    "successes",
    "recovered",
    "lost",
    "status",
}
_events = None


def censored(ep):
    return ep["outcome"] == "policy_timeout" or (
        ep["outcome"] == "policy_error"
        and ep["error_type"] == "CandidateExited"
        and ep["policy_s"] >= 0.9 * sandbox.CPU_SECONDS
    )


def compare(left, right):
    """Permit only a strict common physical prefix ending in a resource error."""
    a, b = left["episode"], right["episode"]
    if trajectory(left) == trajectory(right):
        return None
    n, m = len(a["actions"]), len(b["actions"])
    k = min(n, m)
    if (
        left["policy"] != right["policy"]
        or left["simulator"] != right["simulator"]
        or left["policy_timeout_s"] != right["policy_timeout_s"]
        or any(
            a[key] != b[key]
            for key in ("task", "seed", "limit", "layout_hash", "reset_sensor_hash")
        )
        or a["actions"][:k] != b["actions"][:k]
        or a["state_hashes"][: k + 1] != b["state_hashes"][: k + 1]
        or left.get("driver", [])[:k] != right.get("driver", [])[:k]
        or not ((n <= m and censored(a)) or (m <= n and censored(b)))
        or (n == m and a["outcome"] == b["outcome"] and a["error_type"] == b["error_type"])
    ):
        raise ValueError(f"Unexplained shared execution difference on {a['task']}/{a['seed']}")
    return {
        "scene": a["seed"],
        "policy": left["policy"],
        "common_actions": k,
        "lengths": [n, m],
        "outcomes": [a["outcome"], b["outcome"]],
        "error_types": [a["error_type"], b["error_type"]],
        "policy_seconds": [a["policy_s"], b["policy_s"]],
        "native_changed": left["success"] != right["success"],
    }


def check_peer(root, job, slot, peer, decision):
    other = peer["decision"]
    if not decision.get("policy") or any(
        decision.get(k) != other.get(k) for k in (decision.keys() | other.keys()) - _VARIABLE
    ):
        raise ValueError("Identical proposals yielded different programs or edits")
    paths = [logs.folder(root / key, slot) for key in (peer["key"], job.key)]
    changes = []
    for scene in job.scenes:
        result = compare(*(logs.read(path / f"{scene}.json") for path in paths))
        if result is not None:
            changes.append({"earlier": peer["key"], "later": job.key, "slot": slot, **result})
    if not changes:
        raise ValueError("Different decisions without a runtime-censored episode")
    if _events is None:
        raise RuntimeError("Run under the explicit amendment context")
    _events.extend(changes)


def _search(job, trials, points, peers, provider, scratch, stop):
    journal = trials.journal
    history, curve = [], []
    chain = None
    interrupted = False
    for slot in range(1, stop + 1):
        path = logs.folder(journal.path / job.key, slot)
        temp = logs.folder(scratch, slot)
        temp.mkdir(parents=True)
        request = engine._request(scratch, job, history)
        journal.fixed(path / "request.json", request)
        founder = slot <= design.FOUNDERS
        # A fresh control gets no parent or previous outcomes. Its later draws
        # never consume a peer's fallback initialization, even on a byte match.
        share = founder or (job.condition != "fresh" and not interrupted)
        fingerprint = logs.digest(request)
        size = len(json.dumps(request["body"]).encode())
        key = (None if founder else chain, fingerprint)
        peer = peers.get(key) if share else None
        origin, generation = _reply(journal, job, path, request, fingerprint, size, peer, provider)
        logs.write(temp / "response.json", {"generation": generation})
        row, source = engine._prepare(temp, request, generation, history, patches=True)
        row["origin"] = origin
        row["request_sha256"] = fingerprint
        row["request_bytes"] = size
        if origin == "oversize":
            row["diagnostic"] = f"Prompt exceeds the {design.MAX_BYTES}-byte request limit"
        row["shared_from"] = peer["key"] if origin == "shared" else None
        row["model"] = generation["model"] if generation else None
        if source is not None:
            journal.program(path / "program.py", source)
            trials.search(path, job, source, row, history)
        if (
            job.condition == "random"
            and row["operation"] == "mutate"
            and row["edit"]["evidence"]["phase"] == "place"
        ):
            row["draw"] = random_draw(job, slot)
        journal.fixed(path / "decision.json", row)
        decision = engine.decision(row)
        interrupted = interrupted or row["status"] == "interrupted"
        chain = logs.digest([chain, fingerprint, generation, decision])
        if share:
            if peer and not (interrupted or peer["interrupted"]) and decision != peer["decision"]:
                check_peer(journal.path, job, slot, peer, decision)
            peers.setdefault(
                key,
                {
                    "key": job.key,
                    "generation": generation,
                    "decision": decision,
                    "interrupted": interrupted,
                },
            )
        history.append(row)
        if slot in points:
            curve.append(_leader(job, history))
    return {
        "curve": curve,
        "decisions": _mutations(job, history),
        "proposals": [
            {
                **{k: v for k, v in row.items() if k not in ("trials", "edit")},
                "anchor": row.get("edit", {}).get("anchor"),
                "allowed": row.get("edit", {}).get("allowed"),
            }
            for row in history
        ],
        "usage": population.summary(job, history),
    }


@contextmanager
def applied():
    """Scope the one-line amendment to collection or read-only reconstruction."""
    global _events
    if searches._search is _search or _events is not None:
        raise RuntimeError("Amendment is already active")
    original = searches._search
    searches._search = _search
    _events = []
    try:
        yield _events
    finally:
        _events = None
        searches._search = original


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("search", "validate", "test", "rehearse"):
        from .__main__ import main as invoke
    else:
        # No scheduling adapter or simulator for audit and analysis.
        from study.__main__ import main as invoke
    with applied() as events:
        invoke()
        print(f"Amendment 1 checked {len(events)} shared episode differences", file=sys.stderr)


if __name__ == "__main__":
    main()
