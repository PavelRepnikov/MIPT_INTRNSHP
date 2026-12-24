"""Verify entry into a visible peer's exact functions on a sampled training rollout."""

import math
import time

from evaluator import protocol, recording, sandbox
from evaluator.rollout import Episode
from search import logs

from . import collect, library, movies, probes, program, readings
from . import design as d

# A shadow packet has one tag and six exact ten-bit integers. Multiple
# entries into one function on the same step count only once.
HEAD = b"""
__hits = [0]*6
def __helper_entry(index):
    __hits[index//10] |= 1 << (index%10)
"""
TAIL = b"""
__model_act = act
def act(obs):
    global __note
    __hits[:] = [0]*6
    action = __model_act(obs)
    __note = (255, *__hits)
    return action
"""


def mark(text, v, names):
    if not 1 <= len(names) <= 60:
        return None
    try:
        inserted = library.parse(text, tuple(names))
    except ValueError:
        return None
    source = program.HEADER.format(v=v).encode() + HEAD + inserted.encode() + TAIL
    if len(source) + len(probes.SUFFIX) > protocol.MAX_SOURCE:
        return None
    return source


def decode(events, count, names):
    """Require one valid packet for each original command or discard everything."""
    if (
        not isinstance(events, list)
        or not 1 <= len(names) <= 60
        or len(events) != count
        or not count
    ):
        return None
    entered = {name: {"steps": 0, "first": None, "last": None} for name in names}
    total = 0
    for i, event in enumerate(events):
        if not (
            isinstance(event, list)
            and len(event) == 8
            and type(event[0]) is int
            and type(event[1]) is int
            and event[:2] == [i, 255]
            and all(type(n) in (float, int) and 0 <= n < 1024 and int(n) == n for n in event[2:])
        ):
            return None
        mask = sum(int(n) << (10 * k) for k, n in enumerate(event[2:]))
        if mask >> len(names):
            return None
        total += bool(mask)
        for k, name in enumerate(names):
            if mask & (1 << k):
                item = entered[name]
                if not item["steps"]:
                    item["first"] = i
                item["last"] = i
                item["steps"] += 1
    return {"steps": total, "entries": entered}


def measure(frames, task, result, text, v, names):
    source = mark(text, v, names)
    if not source:
        return {"status": "unavailable", "events": []}
    with probes.worker(d.TASKS[task], source) as shadow:
        env = movies.Instrumented(collect._env, frames, shadow)
        ep = Episode(**result["episode"])
        recording.replay(env, ep, result["simulator"])
        report = shadow.finish(ep.actions)
    if report["status"] == "matched" and not decode(report["events"], len(ep.actions), names):
        return {"status": "unavailable", "events": []}
    return {"status": report["status"], "events": report["events"]}


def record(dest, path, text, version, frames, task, binding):
    start = time.monotonic()
    packet = logs.read(path)
    d.check(logs.digest(packet) == binding["trial"], "helper replay input")
    observed = measure(frames, task, packet["result"], text, version["v"], binding["names"])
    logs.write(dest, {**binding, **observed, "seconds": time.monotonic() - start})


def verified(item, binding, n):
    d.check(
        set(item) == set(binding) | {"status", "events", "seconds"}
        and all(item[k] == v for k, v in binding.items()),
        "helper replay binding",
    )
    d.check(
        type(item["seconds"]) in (int, float)
        and math.isfinite(item["seconds"])
        and item["seconds"] >= 0,
        "helper replay clock",
    )
    if item["status"] != "matched":
        d.check(
            item["status"] in ("unavailable", "diverged") and item["events"] == [],
            "discard unverified helper telemetry",
        )
        return None
    report = decode(item["events"], n, binding["names"])
    d.check(report is not None, "complete helper telemetry")
    return report


def strict(row, shared, reports, index):
    """Observed temporal order only. Other simultaneous edits can change the action."""
    link = row.get("link")
    result = row["reuse"]
    if (
        result["status"] != "paired"
        or not link
        or link["source"] != result["source"]
        or link["source"] != result["full_example"]
        or not reports.get("0")
        or not reports.get("1")
    ):
        return False
    a, b = (v["train"][index] for v in row["versions"][:2])
    change = row["first_move_diff"][0][index]
    names = link["requested"]
    if (
        change is None
        or not 0 <= change < min(a["steps"], b["steps"])
        or "interrupted" in (a["result"], b["result"])
        or any(reports["0"]["entries"][n]["steps"] for n in names)
    ):
        return False
    return any(
        shared[n]["new"]
        and (first := reports["1"]["entries"][n]["first"]) is not None
        and first <= change
        for n in names
    )


def attach(slot, rows, book, row, live):
    """Sample both arms by the same rule, with no change to physical scores."""
    shared = library.shared(slot, rows, row)
    evidence = {
        "link": row.get("link"),
        "shared": shared,
        "index": None,
        "versions": {},
        "strict": False,
    }
    row["reuse"]["helpers"] = evidence
    if not shared:
        return
    d.check(
        all(len(v["train"]) == len(book.seeds) > 0 for v in row["versions"]),
        "complete helper trials",
    )
    names = sorted(shared)
    index = readings.choose(row)
    evidence["index"] = index
    reports = evidence["versions"]
    folder = book.root / "helpers"
    if live:
        folder.mkdir(exist_ok=True, parents=True)
    jobs = []
    for v in row["versions"]:
        reports[str(v["v"])] = None
        path = collect.path_for(book.folder, v["policy"], book.seeds[index])
        packet = logs.read(path)
        result = packet["result"]
        if not result or not (n := len(result["episode"]["actions"])):
            continue
        raw = program.bind(row["text"], v["v"])
        d.check(sandbox.identifier(raw) == v["policy"] == result["policy"], "helper replay source")
        binding = {
            "version": v["name"],
            "index": index,
            "trial": logs.digest(packet),
            "names": names,
        }
        dest = folder / (v["name"] + ".json")
        future = None
        if live and not dest.exists():
            if (book.root / "PAUSE").exists():
                raise collect.Paused("Paused before helper replay")
            future = book.pool.submit(
                record, dest, path, row["text"], v, book.frames, book.key, binding
            )
        jobs.append((v, binding, dest, n, future))
    for v, binding, dest, n, future in jobs:
        if future:
            future.result()
        item = logs.read(dest)
        reports[str(v["v"])] = report = verified(item, binding, n)
        row.setdefault("helper_diagnostics", {})[v["name"]] = {
            "record": logs.digest(item),
            "seconds": item["seconds"],
            "matched": report is not None,
        }
    evidence["strict"] = strict(row, shared, reports, index)
    if training := row["reuse"].get("training"):
        training["helper_layout"] = index
        training["helper_steps"] = [reports[k] and reports[k]["steps"] for k in ("0", "1")]
