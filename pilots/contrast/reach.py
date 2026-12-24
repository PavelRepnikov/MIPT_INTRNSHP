"""Line-level measurements made only in a diagnostic copy during command playback."""

import json
import subprocess
import sys
from pathlib import Path

from discovery import movies, probes
from discovery.design import check
from evaluator import protocol, sandbox

from . import signals

PARSER = Path(__file__).with_name("_sites.py")
CAMERAS = movies.APIS
MASK = (1 << 20) - 1
PRELUDE = b"""
__coverage = 0
def __hit(index):
    global __coverage
    __coverage |= 1 << index
"""
REPORT = b"""
def __with_camera(original, hit):
    names = ("landmarks","track_peg","track_piece","hook","point_cloud","box_pose")
    class Meter:
        def __getattr__(self, key):
            op = getattr(original,key)
            if key not in names:
                return op
            def measured(*a, **kw):
                result = op(*a, **kw)
                hit(108 + 2 * names.index(key) + (result is not None))
                return result
            return measured
    return Meter()
robot = __with_camera(robot,__hit)
__counted_act = act
def act(obs):
    global __note, __coverage
    __coverage = 0
    output = __counted_act(obs)
    __note = (254,) + tuple(((__coverage >> shift) & 1048575) / 1024.0
                            for shift in range(0,120,20))
    return output
"""


def instrument(parent, text):
    """Only parse in a resource-limited child. Do not execute or import the program."""
    task = subprocess.run(
        [sys.executable, "-IBS", str(PARSER)],
        input=json.dumps([parent, text]).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=6,
        env={},
        check=True,
    )
    result = json.loads(task.stdout)
    check(len(result["sites"]) <= min(108, result["eligible"]), "bounded statement subset")
    return result


def source(v, parsed):
    body = signals.HEADER.format(v=v).encode() + PRELUDE + parsed["text"].encode() + REPORT
    check(len(body + probes.SUFFIX) <= protocol.MAX_SOURCE, "shadow budget")
    return body


def prepare(rows):
    programs, specs = {}, {}
    for k, row in rows.items():
        if row["arm"] == "anchor" or not row["versions"]:
            continue
        base = row["base"]
        other = rows[base[0]]
        check(
            other["turn"] < row["turn"] and other["arm"] in (row["arm"], "anchor"),
            "admitted prior base",
        )
        parsed = instrument(other["text"], row["text"])
        specs[k] = {
            "base": base,
            "sites": parsed["sites"],
            "eligible": parsed["eligible"],
            "variants": {},
        }
        for v in row["versions"]:
            shadow = source(v["v"], parsed)
            programs[v["name"]] = shadow
            specs[k]["variants"][v["name"]] = sandbox.identifier(shadow)
    return programs, specs


def signal(indexed):
    """Collect change points even if the logger is silent throughout an action."""
    check(len(indexed) == 6, "six data words")
    raw = [x * 1024 for x in indexed]
    check(all(0 <= x <= MASK and int(x) == x for x in raw), "exact words")
    return sum(int(x) << (20 * i) for i, x in enumerate(raw))


def encode(log, n):
    if log["status"] != "matched":
        check(not log["events"], "discarded stream")
        return {"status": log["status"], "seconds": log["seconds"], "changes": []}
    check(len(log["events"]) == n, "observation per accepted action")
    changes = []
    last = None
    for i, (step, key, *vals) in enumerate(log["events"]):
        check(i == step and key == 254, "ordered diagnostic words")
        flags = signal(vals)
        if flags != last:
            changes.append([step, f"{flags:030x}"])
            last = flags
    return {"status": "matched", "seconds": log["seconds"], "changes": changes}


def decode(item, n, sites):
    changes = item["changes"]
    check(
        item["status"] in ("matched", "diverged", "unavailable") and item["seconds"] >= 0,
        "diagnostic response",
    )
    if item["status"] != "matched":
        check(not changes, "drop unmatched measurements")
        return None
    check((not n and not changes) or (n > 0 and changes and changes[0][0] == 0), "start step")
    data = []
    prev = None
    for t, bits in changes:
        x = int(bits, 16)
        check(
            0 <= t < n
            and f"{x:030x}" == bits
            and x < 1 << 120
            and x != prev
            and not ((x & ((1 << 108) - 1)) >> sites),
            "canonical coverage",
        )
        if prev is not None:
            check(t > len(data), "increasing step")
            data.extend([prev] * (t - len(data)))
        prev = x
    data.extend([prev] * (n - len(data)))
    return data


def describe(job, spec, trace, item, row):
    sites = spec["sites"]
    data = decode(trace, job["steps"], len(sites))
    record = {
        k: job[k] for k in ("record", "unit", "task", "stage", "version", "arm", "index", "steps")
    }
    record.update(
        status=trace["status"],
        seconds=trace["seconds"],
        sites=len(sites),
        eligible=spec["eligible"],
        shadow=spec["variants"][job["version"]],
    )
    marker = sum(1 << i for i, s in enumerate(sites) if s["kind"] == "trace255")
    branch = sum(1 << i for i, s in enumerate(sites) if s["kind"] in ("then", "else"))
    edited = ((1 << len(sites)) - 1) ^ marker
    when = row["run_at"]
    mask = 0
    for flags in data or ():
        mask |= flags

    def first(bits):
        return next((i for i, v in enumerate(data or ()) if v & bits), None)

    notes = item["notes"]
    measured = (
        [e[0] for e in notes["events"] if e[1] == 255] if notes["status"] == "matched" else None
    )
    visited = [i for i, v in enumerate(data or ()) if v & marker]
    present = data is not None and bool(data)
    # A direct call site can be reached with an invalid argument. Dynamic tags and
    # aliased functions can be logged without a literal statement in the map.
    record.update(
        hit=f"{mask:030x}" if present else None,
        report_sites=marker.bit_count(),
        report_at=first(marker),
        report_steps=len(visited) if present else None,
        logged_steps=len(measured) if measured is not None else None,
        same_steps=int(measured == visited) if present and measured is not None else None,
        edit_sites=edited.bit_count(),
        edit_hit=(mask & edited).bit_count() if present else None,
        edit_at=first(edited),
        branch_sites=branch.bit_count(),
        branch_hit=(mask & branch).bit_count() if present else None,
        branch_at=first(branch),
        edit_on_run=int(bool(data[int(when)] & edited)) if present and when else None,
        branch_on_run=int(bool(data[int(when)] & branch)) if present and when else None,
    )
    for k, name in enumerate(CAMERAS):
        bit = 1 << (108 + 2 * k)
        record[name + "_none"] = first(bit)
        record[name + "_value"] = first(bit << 1)
    camera = ((1 << 12) - 1) << 108
    record["camera_at"] = first(camera)
    record["camera_later"] = next(
        (i for i, v in enumerate(data or ()) if i > 0 and v & camera), None
    )
    record["camera_after_run"] = next(
        (i for i, v in enumerate(data or ()) if when and i > int(when) and v & camera), None
    )
    return record
