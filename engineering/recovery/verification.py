"""Validate provenance and complete replay coverage for each supplemental experiment."""

import csv
import json
from collections import Counter

from experiments import records
from search import logs

from . import replay as engine
from .protocol import require


def verify_repeats(result, d, replay):
    path = replay.OUTPUT
    report = json.loads((path / "summary.json").read_bytes())
    proof = logs.read(path / "manifest.json")
    require(
        proof["study"] == d.ID
        and proof["registration"] == result["registration"]
        and proof["receipts"]
        == {k: logs.digest(logs.read(f)) for k, f in zip(d.STAGES, d.RECEIPTS, strict=True)}
        and proof["workers"] == 4,
        "repeat scope",
    )
    require(
        proof["implementation"] == engine.implementation(replay.SCHEDULE),
        "supplement execution code",
    )
    with (path / "comparisons.csv").open(newline="") as stream:
        comparisons = list(csv.DictReader(stream))
    require(
        set(report["stages"]) == set(replay.SCHEDULE.stages) == {r["stage"] for r in comparisons},
        "repeated stages",
    )
    for name, stats in report["stages"].items():
        rows = [r for r in comparisons if r["stage"] == name]
        require(
            stats["comparisons"] == len(rows) == result["cost"][name]["executions"]["episodes"]
            and len({r["key"] for r in rows}) == stats["executions_reserved"]
            and Counter(r["classification"] for r in rows) == stats["classifications"]
            and sum(r["native_changed"] == "True" for r in rows) == stats["native_changed"]
            and records.file_hash(path / (name + ".json.xz")) == stats["sha256"],
            "repeat counts",
        )
    return report
