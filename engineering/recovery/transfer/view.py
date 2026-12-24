"""Join the two historic controllers, every transfer proposal and fresh results for inspection."""

import csv
import json
import lzma
from collections import defaultdict

from ..protocol import require
from . import check
from . import design as d


def bounds(phases):
    return {name: [location["start"], location["end"]] for name, location in phases.items()}


def payload(directory=d.HERE / "results"):
    summary = check.verify(directory)
    source = json.loads((directory / "sources.json").read_bytes())
    programs = source["recipients"]
    lock = check.read(d.LOCK)
    specs = []
    for slot, (record, controller) in enumerate(zip(lock["recipients"], programs, strict=True), 1):
        choices = {row["arm"]: row for row in summary["screen"] if row["recipient"] == slot}
        fresh = {row["arm"]: row for row in summary["fresh"] if row["recipient"] == slot}
        require(
            list(choices) == list(d.ARMS) and list(fresh) == ["recipient", *d.ARMS], "transfer rows"
        )
        specs.append(
            {
                "study": record["study"],
                "program": controller["definitions"],
                "bounds": bounds(controller["phases"]),
                "scenes": record["scenes"],
                "before": record["outcomes"],
                "choices": choices,
                "fresh": fresh,
                "options": {arm: [] for arm in d.ARMS},
            }
        )
    trials = defaultdict(list)
    with lzma.open(directory / "screen.csv.xz", "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            trials[row["slot"], row["name"]].append(row["outcome"])
    with (directory / "opportunities.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            arm, slot, policy = row["arm"], row["recipient"], row["donor"]
            values = trials[slot, row["name"]] if row["name"] else []
            span = bounds(source["donors"][policy])[row["function"]] if policy else None
            options = specs[int(slot) - 1]["options"][arm]
            require(int(row["priority"]) == len(options) + 1, "display priorities")
            options.append(
                {
                    "pair": int(row["pair"]),
                    "phase": row["function"],
                    "span": span,
                    "result": row["gate"],
                    "values": values,
                }
            )
    require(
        all(len(row) == 192 for r in specs for row in r["options"].values()), "transfer options"
    )
    return specs
