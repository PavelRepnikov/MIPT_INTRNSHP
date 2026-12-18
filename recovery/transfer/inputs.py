"""Reconstruct the complete eligibility scan and read only the required archive members."""

import csv
import hashlib
import tarfile
from collections import defaultdict
from dataclasses import dataclass

from evaluator import protocol as wire
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, program

from .. import protocol as p
from ..protocol import require

MAIN = "report/results/registered/panels.csv"
PILOT = "wrist/detail/results/validation.csv"
SLOTS = "wrist/results/slots.csv"
ALLOCATION = "quartet/results/episodes.csv"
TABLES = MAIN, SLOTS, PILOT, ALLOCATION
# Offsets in the existing evidence indexes. No original run directories are required.
ARCHIVES = {"main": ("report/results/evidence", 4), "allocation": ("quartet/evidence", 2)}


def rows(table):
    with (p.PROJECT / table).open(newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def validation():
    yield "main", (r for r in rows(MAIN) if r["task"] == sim.PEG and r["panel"] == "validation")
    lookup = {(r["job"], r["slot"]): r["policy"] for r in rows(SLOTS)}
    yield (
        "pilot",
        ({**r, "policy": lookup[r["job"], r["slot"]] if r["slot"] else ""} for r in rows(PILOT)),
    )
    yield "allocation", (r for r in rows(ALLOCATION) if r["stage"] == "validation")


def scan(name, entries):
    """Check all uses before collapsing repeated exact programs in order of appearance."""
    groups = defaultdict(list)
    for row in entries:
        if row["policy"]:
            address = row["job"], int(row["checkpoint"]), int(row["slot"]), row["policy"]
            groups[address].append((int(row["scene"]), row["outcome"]))
    seen, selected = {}, []
    for (job, checkpoint, slot, policy), items in groups.items():
        seeds = [s for s, _ in items]
        values = [o for _, o in items]
        require(len(set(seeds)) == len(items) == 20, "complete historical validation")
        if policy in seen:
            require(items == seen[policy], "repeated validation")
            continue
        seen[policy] = items
        if {"success", "policy_error"}.issubset(values):
            selected.append(
                {
                    "study": name,
                    "job": job,
                    "checkpoint": checkpoint,
                    "slot": slot,
                    "policy": policy,
                    "scenes": seeds,
                    "outcomes": values,
                }
            )
    return {"uses": len(groups), "unique": len(seen), "eligible": len(selected)}, selected


def recipients():
    counts, matches = {}, []
    for name, entries in validation():
        counts[name], eligible = scan(name, entries)
        matches.extend(eligible)
    require(
        [x["unique"] for x in counts.values()] == [92, 101, 113]
        and [m["study"] for m in matches] == list(ARCHIVES)
        and len({s for m in matches for s in m["scenes"]}) == 40,
        "historical coverage",
    )
    return counts, matches


def archive(name, stage):
    folder, index = ARCHIVES[name]
    if stage == "validation":
        index = 1
    manifest = f"{folder}/{stage}.json"
    part = logs.read(p.PROJECT / manifest)["parts"][index - 1]
    require(part["name"] == f"{stage}-{index:03d}.tar.xz", "archive shard")
    return manifest, f"{folder}/{part['name']}", part["sha256"]


def members(name, stage, wanted):
    """No extraction to disk. Read named regular files only and bound every buffer."""
    _, path, digest = archive(name, stage)
    path = p.PROJECT / path
    require(records.file_hash(path) == digest, "archived input")
    found = {}
    with tarfile.open(path, "r|xz") as stream:
        for entry in stream:
            if entry.name in wanted:
                require(
                    entry.isfile()
                    and entry.name not in found
                    and 0 < entry.size <= wanted[entry.name],
                    "bounded unique member",
                )
                raw = stream.extractfile(entry).read()
                require(len(raw) == entry.size, "complete archive member")
                found[entry.name] = raw
    require(found.keys() == wanted.keys(), "requested archive members")
    return found


@dataclass(frozen=True)
class Recipient:
    info: dict
    controller: program.Program
    frames: dict[int, bytes]


def restore(info):
    name = info["study"]
    key = f"search/{info['job']}/slots/{info['slot']:04d}/program.py"
    raw = members(name, "search", {key: wire.MAX_SOURCE})[key]
    require(sandbox.identifier(raw) == info["policy"], "historical program digest")
    controller = program.validate(program.definitions(raw).decode())
    require(controller.source == raw, "exact historical source")
    size = 96 + wire.frame_size(False)
    keys = {f"validation/{sim.PEG}/starts/{s}.bin": s for s in info["scenes"]}
    payloads = members(name, "validation", dict.fromkeys(keys, size))
    frames = {}
    for key, scene in keys.items():
        frame = payloads[key]
        require(
            len(frame) == size and hashlib.sha256(frame[32:]).digest() == frame[:32],
            "historical reset",
        )
        frames[scene] = frame
    return Recipient(info, controller, frames)


def load():
    counts, matches = recipients()
    return counts, [restore(r) for r in matches]


def files():
    yield from TABLES
    for study in ARCHIVES:
        for stage in ("search", "validation"):
            manifest, part, _ = archive(study, stage)
            yield manifest
            yield part
