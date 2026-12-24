"""Identify the planned diagnostic subset and compute full and equal-horizon distances."""

import argparse
import csv
import io
import json
import lzma
import math
from collections import Counter, defaultdict
from statistics import median

from recovery.confirmation import approach

from . import check, details
from .scoring import FAULTS, GAP, PRESENT, WIN, require
from .sourcecheck import HERE, digest, read


def select(sets, tags):
    unique, links = {}, []
    for slot, roles in sets:
        for i, parent in enumerate(roles["parent"]):
            before = parent["outcome"]
            if before == GAP:
                continue
            if before in FAULTS:
                group = "fault"
            elif before == WIN:
                group = "win"
            elif any(seq[i]["outcome"] == WIN for seq in roles.values()):
                group = "miss_with_gain"
            else:
                continue
            local = {}
            for role, seq in roles.items():
                r = seq[i]
                if r["outcome"] == GAP:
                    continue
                require(
                    r["scene"] == parent["scene"] and r["index"] == parent["index"] == i + 1,
                    "aligned scenes",
                )
                motion = r["motion"], r["outcome"]
                if motion not in local:
                    name = f"{slot:04}-{i + 1:04}-{len(local)}"
                    require(name not in unique, "playback key")
                    local[motion] = name
                    unique[name] = r
                canonical = unique[local[motion]]
                require(
                    canonical["steps"] == r["steps"] and canonical["entered"] == r["entered"],
                    "physical reuse",
                )
                links.append(
                    {
                        "slot": slot,
                        "index": i + 1,
                        "scene": parent["scene"],
                        "role": role,
                        "group": group,
                        "estimates": tags[parent["scene"]],
                        "before": before,
                        "outcome": r["outcome"],
                        "steps": r["steps"],
                        "record": r["record"],
                        "motion": r["motion"],
                        "key": local[motion],
                        "continuation": int(
                            before in FAULTS
                            and 0 < parent["steps"] < r["steps"]
                            and parent["motion"] == r["prefix"]
                        ),
                    }
                )
    return unique, links


def catalogue(base):
    return select(details.assessed(base), details.tags(base))


def distances(trace):
    radius = trace["radius"]
    return [
        math.hypot(max(0.0, -0.015 - x), max(0.0, abs(y) - radius), max(0.0, abs(z) - radius))
        * 1000
        for x, y, z in trace["xyz_m"]
    ]


def measure(row, trace, canonical):
    require(
        trace["original"] == canonical["record"]
        and trace["entered"] == canonical["entered"]
        and row["motion"] == canonical["motion"]
        and len(trace["xyz_m"]) == row["steps"]
        and 0 < trace["radius"] < trace["half"],
        "playback record",
    )
    if row["steps"]:
        result = approach.measure({**row, "record": canonical["record"]}, trace)
        return {k: v for k, v in result.items() if k not in row}
    require(row["outcome"] in FAULTS and trace["entered"] is None, "empty command sequence")
    return {
        "entered": None,
        "any_depth": 0,
        "any_transverse": 0,
        "separate": 0,
        "nearest_step": None,
        "nearest_mm": None,
        "depth_mm": None,
        "lateral_mm": None,
        "vertical_mm": None,
    }


def describe(items):
    def med(k):
        vals = [r[k] for r in items if r[k] is not None]
        return median(vals) if vals else None

    misses = [r["nearest_mm"] for r in items if r["nearest_mm"] is not None and r["outcome"] != WIN]
    counts = {
        "n": len(items),
        "no_commands": sum(r["steps"] == 0 for r in items),
        "faults": sum(r["outcome"] in FAULTS for r in items),
        "wins": sum(r["outcome"] == WIN for r in items),
        "entered": sum(r["entered"] is not None for r in items),
        "continuations": sum(r["continuation"] for r in items),
        **{k: sum(r[k] for r in items) for k in ("any_depth", "any_transverse", "separate")},
        "nearest_median_mm": med("nearest_mm"),
        "miss_median_mm": median(misses) if misses else None,
    }
    for k in ("common", "full"):
        vals = [r[k + "_change_mm"] for r in items if r[k + "_change_mm"] is not None]
        counts[k] = {
            "comparable": len(vals),
            "closer": sum(x < 0 for x in vals),
            "farther": sum(x > 0 for x in vals),
            "equal": vals.count(0.0),
            "median_change_mm": median(vals) if vals else None,
        }
    return counts


def derive(selected, packets):
    unique, links = selected
    require(unique.keys() == packets.keys(), "complete playback set")
    rows = []
    baselines = {}
    commands = sum(len(v["xyz_m"]) for v in packets.values())
    counts = Counter()
    groups = defaultdict(list)
    for row in links:
        k = row["key"]
        address = row["slot"], row["index"]
        packet = packets[k]
        values = measure(row, packet, unique[k])
        gaps = distances(packet)
        if row["role"] == "parent":
            baselines[address] = gaps
            counts[row["group"]] += 1
        old = baselines[address]
        limit = min(len(old), len(gaps))
        early = full = None
        if limit:
            early = round(min(gaps[:limit]) - min(old[:limit]), 9)
            full = round(min(gaps) - min(old), 9)
            if row["continuation"]:
                require(gaps[:limit] == old, "equal prefix coordinates")
        r = {
            **row,
            **values,
            "common_steps": limit,
            "common_change_mm": early,
            "full_change_mm": full,
        }
        rows.append(r)
        role, group = row["role"], row["group"]
        groups[group, role].append(r)
        if group == "fault":
            side = "protected" if row["estimates"] in PRESENT else "missing"
            groups["fault_" + side, role].append(r)
            if row["outcome"] not in FAULTS:
                groups["cleared", role].append(r)
                kind = "continued" if row["continuation"] else "other"
                groups["cleared_" + kind, role].append(r)
    breakdown = defaultdict(dict)
    for (group, role), items in groups.items():
        breakdown[group][role] = describe(items)
    return rows, {
        "groups": dict(counts),
        "rows": len(rows),
        "recordings": len(unique),
        "commands": commands,
        "by_group": dict(breakdown),
    }


def table(rows):
    if not rows:
        return b""
    file = io.StringIO(newline="")
    writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return file.getvalue().encode()


def verify(base, folder=None):
    folder = folder or base / "approach"
    manifest = read(folder / "manifest.json")
    require(
        manifest["assessment"] == digest(read(base / "assessment.json"))
        and manifest["workers"] == 4
        and not manifest["timing"]["running"]
        and manifest["summary"] == check.sha(folder / "summary.json"),
        "geometry metadata",
    )
    selected = catalogue(base)
    output = folder / "coordinates.json.xz"
    with lzma.open(output, "rt") as file:
        packets = json.load(file)
    rows, summary = derive(selected, packets)
    require(
        {**summary, "coordinates_sha256": check.sha(output)}
        == json.loads((folder / "summary.json").read_bytes()),
        "recomputed geometry",
    )
    with lzma.open(folder / "episodes.csv.xz", "rb") as file:
        require(file.read() == table(rows), "trajectory table")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("case", "main"))
    args = parser.parse_args()
    base = HERE / "case" if args.study == "case" else HERE
    summary = verify(base)
    print("Verified", summary["recordings"], "playbacks and", summary["commands"], "commands")
