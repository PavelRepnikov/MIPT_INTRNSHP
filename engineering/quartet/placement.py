"""Descriptive comparisons of real placement edits against their editable parents."""

import json
from collections import Counter
from dataclasses import asdict

from wrist import advance_scores, advance_signal, analysis, capture, retries, tip_note

from .recount import digest, require


def position(request, slot):
    return request["job"], int(request[slot])


def census(flat):
    requests = [r for r in flat["slots"] if r["placement_note"] == "1"]
    parents = {position(r, "anchor") for r in requests}
    edited = {position(r, "slot") for r in requests}
    episodes = {}
    for e in flat["episodes"]:
        if e["stage"] != "search":
            continue
        key = position(e, "slot")
        if key in parents or key in edited:
            episodes.setdefault(key, []).append(e)
    require(set(episodes) == parents | edited, "recorded slots")
    for r in requests:
        a, b = (episodes[position(r, k)] for k in ("anchor", "slot"))
        require(
            r["allowed"] == "place"
            and r["arm"] == "wrist"
            and int(r["anchor"]) < int(r["slot"])
            and len(a) == len(b) == 8
            and [e["scene"] for e in a] == [e["scene"] for e in b]
            and all(e["commands"] for e in a),
            "placement request",
        )
    return requests, parents, episodes


def event(data):
    actions, driver = data["actions"], data["driver"]
    # No evaluator label enters the warning.
    warning = tip_note.observe(data["public"], driver, actions)
    width = advance_signal.WINDOW
    physical = advance_scores.physical(data["reference"], actions)
    ends = {
        i + width
        for i, (state, _) in enumerate(physical)
        if state == "match" and all(c == capture.PLACE for c in driver[i : i + width])
    }
    return warning, ends


def sample(e, data, parent):
    phases, actions = data["driver"], data["actions"]
    tick = phases.index(capture.PLACE) if capture.PLACE in phases else None
    require(
        data["record"] == e["record"]
        and digest(actions) == e["commands"]
        and len(actions) == int(e["steps"])
        and len(phases) == len(actions)
        and e["entry_tick"] == ("" if tick is None else str(tick)),
        "original commands and phases",
    )
    warning, ends = event(data)
    row = {
        **{
            k: e[k] for k in ("group", "rep", "job", "slot", "scene", "policy", "record", "outcome")
        },
        "parent": int(parent),
        "steps": len(actions),
        "first_place": tick + 1 if tick is not None else None,
        "entered": int(bool(e["entered"])),
        **asdict(warning),
        "first_physical_end": min(ends, default=None),
        "confirmed": int(warning.end in ends),
    }
    return row, warning


def change(a, b):
    """Report a one-based command index. A change in length alone has no such index."""
    first = next((i for i, (x, y) in enumerate(zip(a, b, strict=False), 1) if x != y), None)
    return first, first is None and len(a) != len(b)


def paired(request, a, b, signals, actions, raw):
    before = signals[a["record"]]
    child = b["record"] if b["commands"] else None
    after = signals[child] if child else None
    first, length = None, False
    if after:
        first, length = change(actions[a["record"]], actions[child])
        if raw:
            truth = analysis.motion(raw[a["record"]], raw[child])
            require(
                truth["change"] == (first - 1 if first else None)
                and truth["length_only"] == length,
                "matched command prefix",
            )
    prior = first is not None and (before["first_place"] is None or first < before["first_place"])
    if after is None:
        timing = "absent"
    elif first is None:
        timing = "length_only" if length else "same"
    elif prior:
        timing = "before_placement"
    elif before["end"] is None:
        timing = "no_warning"
    elif first <= before["end"]:
        timing = "by_warning"
    else:
        timing = "later"
    return {
        **{k: request[k] for k in ("group", "rep", "job", "anchor", "slot", "status")},
        "scene": a["scene"],
        "before": a["record"],
        "after": child,
        "first_change": first,
        "timing": timing,
        "warning_end": before["end"],
        "confirmed": before["confirmed"],
        "after_event": int(bool(after["first_physical_end"])) if after else None,
        "after_entry": after["entered"] if after else None,
        "before_outcome": a["outcome"],
        "after_outcome": b["outcome"],
        "gain": int(bool(after) and a["outcome"] != "success" and b["outcome"] == "success"),
        "loss": int(bool(after) and a["outcome"] == "success" and b["outcome"] != "success"),
    }


def proposal(r, pairs, notes, limit, request=None):
    text = tip_note.message(notes)
    size = int(r["request_bytes"]) + (len(json.dumps(text + "\n\n").encode()) - 2 if text else 0)
    if request is not None:
        require(digest(request) == r["request"], "parent request")
        body = request["body"]
        preview = retries.prototype(body, text) if text else body
        require(len(json.dumps(preview).encode()) == size, "unsent message length")
    return {
        **{k: r[k] for k in ("group", "rep", "job", "anchor", "slot", "status", "operation")},
        "selected": int(r["selected"]),
        "retained": int(r["retained"]),
        "attempts": sum(bool(p["after"]) for p in pairs),
        "changed": sum(bool(p["first_change"]) for p in pairs),
        "warnings": sum(bool(p["warning_end"]) for p in pairs),
        **{key: sum(p[key] for p in pairs) for key in ("confirmed", "gain", "loss")},
        "message": digest(text) if text else None,
        "original_bytes": int(r["request_bytes"]),
        "preview_bytes": size,
        "fits": int(size <= limit),
    }


def summarize(samples, requests, pairs):
    parents = [s for s in samples if s["parent"]]
    flags = [s for s in parents if s["end"]]
    changes = [r for r in requests if r["changed"]]
    observed = [r for r in pairs if r["after"]]
    matches = [r for r in observed if r["confirmed"]]

    def transitions(rows):
        return {
            "n": len(rows),
            "timing": dict(Counter(r["timing"] for r in rows)),
            "still_event": sum(r["after_event"] for r in rows),
            "entered": sum(r["after_entry"] for r in rows),
            "outcomes": dict(Counter(r["after_outcome"] for r in rows)),
            "gains": sum(r["gain"] for r in rows),
            "losses": sum(r["loss"] for r in rows),
        }

    return {
        "replayed": len(samples),
        "actions": sum(r["steps"] for r in samples),
        "parents": {
            "proposals": len({(r["job"], r["slot"]) for r in parents}),
            "trials": len(parents),
            "physical": sum(bool(r["first_physical_end"]) for r in parents),
            "warnings": len(flags),
            "confirmed": sum(r["confirmed"] for r in flags),
            "successful_warnings": sum(r["outcome"] == "success" for r in flags),
            "sources": dict(Counter(r["source"] for r in parents)),
        },
        "edits": {
            "requests": len(requests),
            "jobs": len({r["job"] for r in requests}),
            "statuses": dict(Counter(r["status"] for r in requests)),
            "changed": len(changes),
            "retained": sum(r["retained"] for r in requests),
            "selected": sum(r["selected"] for r in requests),
            "more_wins": sum(r["gain"] > r["loss"] for r in requests),
            "fewer_wins": sum(r["gain"] < r["loss"] for r in requests),
            "with_warning": sum(bool(r["warnings"]) for r in requests),
            "with_confirmation": sum(bool(r["confirmed"]) for r in requests),
            "flagged_jobs": len({r["job"] for r in requests if r["warnings"]}),
            "too_large": sum(not r["fits"] for r in requests),
            "max_bytes": max((r["preview_bytes"] for r in requests), default=None),
        },
        "assigned": len(pairs),
        "observed": transitions(observed),
        "confirmed_parent": transitions(matches),
    }
