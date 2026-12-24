"""Measure how often two reliable but unsuccessful programs made different progress."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from . import design as d
from . import results, sensors

OBJECT = {"peg": "", "kits": "", "assembly": "piece_1_", "hang": "frame_"}
EVENTS = ("lifted", "grasped")


def direction(x):
    return int(x > 0) - int(x < 0)


def pairs(before, after, key):
    """Match by layout index and seed even when the ledger rows arrive out of order."""
    d.check(len(before) == len(after) and before, "paired progress samples")
    order = sorted(before)
    d.check(order == sorted(after) == list(range(len(before))), "progress coverage")
    d.check(all(before[i]["seed"] == after[i]["seed"] for i in order), "progress starts")
    report = {}
    for trial, side in ((before, "leader"), (after, "proposal")):
        report[f"{side}_faults"] = sum(row["outcome"] in sensors.FAULTS for row in trial.values())

    def reached(row, event):
        if event == "success":
            return row["outcome"] == "success"
        tags = {s.split("=", 1)[0] for s in row["milestones"].split()}
        return OBJECT[key] + event in tags

    for event in ("success", *EVENTS):
        change = [int(reached(after[i], event)) - int(reached(before[i], event)) for i in order]
        report[event + "_gains"] = change.count(1)
        report[event + "_losses"] = change.count(-1)
        report[event + "_delta"] = sum(change)
        if event == "success":
            report["both_missed_all"] = not any(
                reached(r, event) for item in (before, after) for r in item.values()
            )
    return report


def analyze(programs, trials):
    panels = defaultdict(dict)
    for r in trials:
        if r["stage"] == "test":
            continue
        d.check(r["stage"] in d.STAGES[:3] and r["outcome"] in sensors.OUTCOMES, "progress trial")
        panel = "validation" if r["stage"] == "validation" else "train"
        key = (r["task"], r["version"], panel)
        i = int(r["index"])
        d.check(i not in panels[key], "unique progress observation")
        panels[key][i] = r
    rows = []
    for program in programs:
        leader = program["leader"]
        k = program["task"]
        if not leader or int(program["turn"]) <= d.FOUNDERS:
            continue
        for v in range(int(program["versions"])):
            name = f"{program['id']}.{v}"
            item = {"task": k, "branch": program["arm"], "version": name, "leader": leader}
            for panel in ("train", "validation"):
                old, new = panels[k, leader, panel], panels[k, name, panel]
                d.check(len(old) == len(new) == d.SIZES[panel], "full progress panel")
                info = pairs(old, new, k)
                item.update({panel + "_" + col: val for col, val in info.items()})
                if panel == "train":
                    item["focus"] = (
                        info["both_missed_all"]
                        and info["leader_faults"] == info["proposal_faults"] == 0
                    )
            for event in EVENTS:
                x = direction(item["train_" + event + "_delta"])
                y = direction(item["validation_" + event + "_delta"])
                item[event + "_direction"] = (
                    "same" if x and x == y else "reversed" if x and y else "tie" if x else "flat"
                )
            rows.append(item)
    return rows


def summary(rows, event):
    d.check(event in EVENTS, "registered event")
    focus = [r for r in rows if r["focus"]]
    result = {"total": len(rows), "focus": len(focus)}
    for sign, label in ((1, "more"), (-1, "fewer")):
        group = [r for r in focus if direction(r["train_" + event + "_delta"]) == sign]
        result[label] = len(group)
        for outcome in ("same", "tie", "reversed"):
            result[label + "_" + outcome] = sum(r[event + "_direction"] == outcome for r in group)
    result["flat"] = len(focus) - result["more"] - result["fewer"]
    return result


def read_tables(data=results.DATA):
    def read(name):
        with (data / name).open(newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))

    return analyze(read("programs.csv"), read("trials.csv"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=results.DATA)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    rows = read_tables(args.data)
    payload = results.tabular(rows) if rows else b"task,branch,version,leader,focus\n"
    path = args.data / "progress.csv"
    if not args.verify:
        with path.open("xb") as file:
            file.write(payload)
    d.check(path.read_bytes() == payload, "repeated progress changes")
    for event in EVENTS:
        print(event, summary(rows, event))


if __name__ == "__main__":
    main()
