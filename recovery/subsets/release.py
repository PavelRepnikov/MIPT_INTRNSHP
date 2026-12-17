"""Verify the phase tables, stored repeats and optionally the full phase journals."""

import csv
import json
from collections import Counter

from experiments import records
from search import logs

from .. import replay as engine
from ..protocol import require
from . import check, evidence, export, replay, run
from . import design as d
from .observations import Study

REVIEW = (
    "check.py",
    "registration.json",
    "choices.json",
    "assessment.json",
    "results/choices.csv",
    "results/screen.csv",
    "results/pairs.csv",
    "results/episodes.csv.xz",
    "results/summary.json",
    "results/intervals.json",
    "replication/summary.json",
)


def verify_repeats(result):
    path = replay.OUTPUT
    report = json.loads((path / "summary.json").read_bytes())
    proof = logs.read(path / "manifest.json")
    require(
        proof["study"] == d.ID
        and proof["registration"] == result["registration"]
        and proof["receipts"]
        == {k: logs.digest(logs.read(f)) for k, f in zip(d.STAGES, d.RECEIPTS, strict=True)}
        and proof["workers"] == 4,
        "phase repeat scope",
    )
    require(
        proof["implementation"] == engine.implementation(replay.SCHEDULE), "phase execution code"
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
            "phase repeat counts",
        )
    return report


def verify(*, full=False):
    result = check.verify(intervals=True)
    verify_repeats(result)
    if full:
        if d.ROOT.exists():
            evidence.verify(against=d.ROOT)
        else:
            evidence.restore()
        print("Phase archives verified", flush=True)
        run.run("test", audit=True)
        study = Study()
        require(
            logs.read(replay.OUTPUT / "manifest.json")
            == {**engine.manifest(study, replay.SCHEDULE), "workers": 4},
            "phase replay files",
        )
        export.build(study, verify=True)
        replay.verify(study)
    print("Verified", d.ID, flush=True)
