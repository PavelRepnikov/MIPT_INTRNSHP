"""Relate the fixed upstream change to the two public estimates on each saved reset."""

import csv
import json
import lzma
import math
import statistics
import tempfile
from pathlib import Path

from evaluator import protocol as wire
from evaluator import simulator as sim
from evaluator import vision
from report.diagnostics import _csv, _json

from .. import panels
from ..protocol import require
from ..subsets import design as phases
from . import check, example
from . import design as d

OUTPUT = d.HERE / "sensors"
GROUPS = {(1, 1): "both", (1, 0): "default", (0, 1): "square", (0, 0): "neither"}
COUNTS = (
    "assigned",
    "observed",
    "incomplete",
    "original_key_errors",
    "original_faults",
    "faults",
    "cleared",
    "new_faults",
    "continued",
    "original_wins",
    "wins",
    "kept",
    "lost",
    "gained",
    "kept_identical",
    "fault_to_win",
    "fault_to_miss",
    "identical",
)


def separation(obs):
    lm = vision.landmarks(obs, "peg")
    alt = vision.peg_opening(obs, lm["face"], lm["half"], square=True)
    mm = 1000 * math.dist(lm["target"][:3, 3], alt[:3, 3])
    require(math.isfinite(mm), "estimate separation")
    return f"{mm:.9f}"


def readings(root, records):
    result = []
    for group in records:
        a = group[0]
        path = root / "test" / sim.PEG / "starts" / (a["scene"] + ".bin")
        frame = panels.frame(path)
        flags = {k: int(frame["available"][k]) for k in panels.FLAGS}
        distance = ""
        if flags["target"] and flags["square"]:
            distance = separation(wire.decode(path.read_bytes()[96:], False))
        result.append(
            {
                "index": a["index"],
                "scene": a["scene"],
                "reset": frame["sensor"],
                **flags,
                "separation_mm": distance,
            }
        )
    return result


def group_result(items):
    counts = check.compare([a for a, _, _ in items], [b for _, b, _ in items])
    distances = [float(r["separation_mm"]) for _, _, r in items if r["separation_mm"]]
    result = {k: counts[k] for k in COUNTS}
    result.update(
        distances=len(distances),
        median_mm=statistics.median(distances) if distances else None,
        max_mm=max(distances, default=None),
    )
    for k in ("kept", "lost", "gained"):
        result[k + "_indices"] = [
            int(a["index"])
            for a, b, _ in items
            if check.WIN in (a["outcome"], b["outcome"]) and check.compare([a], [b])[k]
        ]
    return result


def summary(records, measurements):
    rows = {name: [] for name in GROUPS.values()}
    rows["all"] = []
    for group, r in zip(records, measurements, strict=True):
        a, b = group[:2]
        require(
            all(
                x["scene"] == r["scene"]
                and x["index"] == r["index"]
                and (x["outcome"] == check.GAP or x["reset"] == r["reset"])
                for x in group
            ),
            "camera match",
        )
        peg, face, target, square = (int(r[k]) for k in panels.FLAGS)
        require(
            all(r[k] in ("0", "1") for k in panels.FLAGS) and max(target, square) <= face <= peg,
            "camera flags",
        )
        distance = r["separation_mm"]
        require(
            bool(distance) == bool(target and square)
            and (not distance or (math.isfinite(float(distance)) and float(distance) >= 0)),
            "distance coverage",
        )
        rows[GROUPS[target, square]].append((a, b, r))
        rows["all"].append((a, b, r))
    return {k: group_result(group) for k, group in rows.items()}


def load(name):
    if name == "discovery":
        report = example.verify()
        opener, source = open, example.OUTPUT / "episodes.csv"
    else:
        require(name == "replication", "panel")
        report = check.verify()
        opener, source = lzma.open, d.HERE / "results" / "episodes.csv.xz"
    columns = {role: [] for role in d.ROLES}
    with opener(source, "rt", newline="") as stream:
        for record in csv.DictReader(stream):
            columns[record["role"]].append(record)
    return list(zip(*columns.values(), strict=True)), report["programs"]["subset"]


def verify(directory=OUTPUT, *, frames=False, create=False):
    results = {}
    for name, run in (("discovery", phases.ROOT), ("replication", d.ROOT)):
        records, totals = load(name)
        path = directory / (name + ".csv")
        if create:
            _csv(path, readings(run, records))
        with path.open(newline="") as stream:
            observed = list(csv.DictReader(stream))
        if frames:
            require(
                observed == [{k: str(v) for k, v in row.items()} for row in readings(run, records)],
                "saved camera frames",
            )
        report = summary(records, observed)
        require(all(report["all"][k] == totals[k] for k in COUNTS), "case totals")
        results[name] = report
    path = directory / "summary.json"
    if create:
        _json(path, results)
    require(results == json.loads(path.read_bytes()), "sensor reports")
    return results


def build():
    require(not OUTPUT.exists(), "new sensor reports")
    with tempfile.TemporaryDirectory(dir=d.HERE) as tmp:
        folder = Path(tmp) / "sensors"
        folder.mkdir()
        verify(folder, create=True)
        folder.rename(OUTPUT)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        build()
    for name, data in verify(frames=True).items():
        print(name, {k: r["assigned"] for k, r in data.items()})
