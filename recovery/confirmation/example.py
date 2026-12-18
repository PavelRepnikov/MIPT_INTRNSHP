"""Audit the 64-start discovery example separately from the fixed-case replication."""

import csv
import json
import lzma
from collections import defaultdict

from report.diagnostics import _csv, _json
from search import logs

from ..protocol import require
from ..subsets import design as phases
from . import check, export
from . import design as d

OUTPUT = d.HERE / "example"


def programs(study):
    assignment = study.assignments[d.SLOT]
    panels = {}
    for role, source in d.policies().items():
        label = role if role == "parent" else "context_" + role
        series = study.series("test", d.SLOT, study.deployment(d.SLOT, label))
        require(
            series.policy == assignment["entries"][label] and series.program.read_bytes() == source,
            "discovery sources",
        )
        panels[role] = series
    return panels


def pick(panels):
    """Show the first parent win and exception. Include gains from faults and lost wins."""
    chosen = {}
    for i, (before, after) in enumerate(zip(panels["parent"], panels["subset"], strict=True), 1):
        if any(values[i - 1] not in check.KNOWN for values in panels.values()):
            continue
        if before == check.WIN:
            chosen.setdefault("original win", i)
            if after != check.WIN:
                chosen.setdefault("lost win", i)
        if before == "policy_error":
            chosen.setdefault("original exception", i)
        if before in check.FAULTS and after == check.WIN:
            chosen.setdefault("fault to win", i)
    return [
        {"index": index, "reasons": [k for k, v in chosen.items() if v == index]}
        for index in dict.fromkeys(chosen.values())
    ]


def derive(rows):
    by_role = defaultdict(list)
    with lzma.open(phases.HERE / "results" / "episodes.csv.xz", "rt", newline="") as stream:
        original = {
            (r["policy"], r["scene"]): r for r in csv.DictReader(stream) if r["slot"] == str(d.SLOT)
        }
    ids = logs.read(d.LOCK)["policies"]
    for row in rows:
        role = row["role"]
        ref = original.pop((row["policy"], row["scene"]))
        require(
            ids[role] == row["policy"]
            and int(row["index"]) == 1 + len(by_role[role])
            and all(
                row[k] == ref[k] for k in ("outcome", "steps", "layout", "reset", "motion", "index")
            ),
            "original 64-start rows",
        )
        by_role[role].append(row)
    require(not original and all(len(by_role[k]) == 64 for k in d.ROLES), "all four discoveries")
    counts = {role: check.compare(by_role["parent"], by_role[role]) for role in d.ROLES}
    return {
        "phase_assessment": logs.digest(logs.read(phases.RECEIPTS[1])),
        "programs": counts,
        "examples": pick({k: [r["outcome"] for r in v] for k, v in by_role.items()}),
    }


def verify(directory=OUTPUT):
    with (directory / "episodes.csv").open(newline="") as stream:
        items = list(csv.DictReader(stream))
    data = derive(items)
    require(data == json.loads((directory / "summary.json").read_bytes()), "example summary")
    return data


def build(study, *, verify_only=False):
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as tmp:
        folder = Path(tmp) / "example"
        folder.mkdir()
        rows = list(export.observations(programs(study)))
        _csv(folder / "episodes.csv", rows)
        with (folder / "episodes.csv").open(newline="") as stream:
            summary = derive(list(csv.DictReader(stream)))
        _json(folder / "summary.json", summary)
        if verify_only:
            for file in folder.iterdir():
                require(file.read_bytes() == (OUTPUT / file.name).read_bytes(), "discovery records")
        else:
            require(not OUTPUT.exists(), "new example destination")
            folder.rename(OUTPUT)
    return verify()


if __name__ == "__main__":
    import argparse

    from ..subsets.observations import Study

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(Study(), verify_only=args.verify), indent=2))
