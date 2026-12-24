"""Choose illustrative training revisions independently of the registered test movies."""

import csv

from . import design as d
from . import progress, sensors
from .design import check


def load():
    with (d.HERE / "results/trials.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def choose(key, rows, trials):
    """Compare a revision to the actual leader shown on the same six starts.

    These are examples picked for interpretation after observing early trials.
    They never contribute observations to a proposal, a ranking or a score.
    """
    lookup = {}
    for trial in trials:
        if trial["task"] == key and trial["stage"] in ("prefix", "fork"):
            k = (trial["version"], int(trial["index"]))
            check(k not in lookup, "one training assignment")
            lookup[k] = trial

    def lifted(trial):
        return progress.OBJECT[key] + "lifted" in {
            tag.split("=")[0] for tag in trial["milestones"].split()
        }

    def reason(earlier, newer):
        if newer["outcome"] == "success" and earlier["outcome"] != "success":
            return "win"
        if lifted(newer) and not lifted(earlier):
            return "lift"
        if earlier["outcome"] in sensors.FAULTS and newer["outcome"] not in sensors.FAULTS:
            return "runs"
        return "motion"

    choices = {}
    fixed = None
    for slot in d.schedule():
        if slot.key != key or slot.name not in rows:
            continue
        row = rows[slot.name]
        if not row["leader"]:
            continue
        for v in row["versions"]:
            for index in range(d.SIZES["train"]):
                before = lookup[row["leader"], index]
                after = lookup[v["name"], index]
                check(before["seed"] == after["seed"], "revision pairing")
                if not min(int(t["steps"]) for t in (before, after)):
                    continue
                if before["motion_sha256"] == after["motion_sha256"]:
                    continue
                if (before["version"], after["version"], index) == (
                    "peg-prefix-02.0",
                    "peg-prefix-03.0",
                    0,
                ):
                    fixed = ("counter", before, after)
                choices.setdefault(reason(before, after), (before, after))
    if fixed is not None:
        return fixed
    for tag in ("win", "lift", "runs", "motion"):
        if tag in choices:
            return (tag, *choices[tag])
    return None
