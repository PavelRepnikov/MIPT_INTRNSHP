"""Post hoc check of the public tip projection on the existing fresh starts.

A larger projection may distinguish programs without helping the same program
distinguish its own attempts. Also compare only starts for which changing the
initial target changes the result. No threshold or policy is selected here.
"""

import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compare(rows, *, within):
    """Count all ordered win-miss pairs. Each start can occur in many pairs."""
    wins = [r for r in rows if r[2]]
    misses = [r for r in rows if not r[2]]
    pairs = higher = tied = 0
    programs = set()
    for a, first, _ in wins:
        for b, second, _ in misses:
            if within and a != b:
                continue
            programs.update((a, b))
            pairs += 1
            higher += first > second
            tied += first == second
    return {
        "programs": len(programs),
        "pairs": pairs,
        "higher": higher,
        "tied": tied,
        "fraction": (higher + 0.5 * tied) / pairs if pairs else None,
    }


def analyze(contacts, trials):
    def key(r):
        return r["group"], r["parent"], r["scene"]

    targets = {}
    for trial in trials:
        if trial["group"] == "development" or not trial["trigger"]:
            continue
        if key(trial) in targets:
            raise ValueError("Duplicate intervention")
        targets[key(trial)] = trial

    panels = {group: {"all": [], "changed": []} for group in ("seen", "new")}
    for contact in contacts:
        group = contact["group"]
        if group == "development":
            continue
        trial = targets.pop(key(contact), None)
        win = int(contact["win"])
        distance = float(contact["projection_mm"])
        if (
            trial is None
            or group not in panels
            or not math.isfinite(distance)
            or not contact["trigger"]
            or trial["trigger"] != contact["trigger"]
            or win not in (0, 1)
            or win != int(trial["selected"])
            or int(trial["zero_shift"]) not in (0, 1)
        ):
            raise ValueError("Inconsistent warning or outcome")
        item = (contact["parent"], distance, win)
        panels[group]["all"].append(item)
        if win != int(trial["zero_shift"]):
            panels[group]["changed"].append(item)
    if targets:
        raise ValueError("Missing projection at warning")
    return {
        panel: {
            stage: {
                "starts": len(rows),
                "wins": sum(r[2] for r in rows),
                "pooled": compare(rows, within=False),
                "same": compare(rows, within=True),
            }
            for stage, rows in subsets.items()
        }
        for panel, subsets in panels.items()
    }


def load():
    with (
        (HERE / "contacts/trials.csv").open() as contacts,
        (HERE / "retreat/paired.csv").open() as trials,
    ):
        return analyze(csv.DictReader(contacts), csv.DictReader(trials))


if __name__ == "__main__":
    print(json.dumps(load(), indent=2))
