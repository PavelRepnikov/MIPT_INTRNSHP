"""Inspect the recorded hand around a program's own first delayed positive, without simulation."""

import argparse
import csv
import io
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check

BEFORE, AFTER = 5, 10
KEYS = ("unit", "stage", "version", "index", "record")
SOURCE = ("case-07/repeat-02", "D.0")


def ticks(t):
    step = int(t["effect_at"])
    last = int(t["steps"])
    check.require(t["effect"] == "1" and 0 <= int(t["run_at"]) < step < last, "later report")
    return range(max(0, step - BEFORE), min(last, step + AFTER) + 1)


def capture(t, item):
    actions = item["episode"]["actions"]
    hand = item["hand"]
    check.require(len(hand) == len(actions) + 1 == int(t["steps"]) + 1, "aligned observations")
    values = {}
    for time in ticks(t):
        command = None
        if time < len(actions):
            g = actions[time][-1]
            command = int(g > 0) - int(g < 0)
        values[time] = [*hand[time][2:], command]
    return values


def windows(trials, data):
    for t in trials:
        if not t["effect_at"]:
            continue
        x = ticks(t)
        values = data[t["record"]]
        check.require(list(values) == list(x), "exact window")
        for step in x:
            z, gap, command = values[step]
            check.require(
                (command is None if step == int(t["steps"]) else command in (-1, 0, 1))
                and all(type(v) is int and abs(v) < 10000 for v in (z, gap)),
                "bounded co-timed measurements",
            )
            yield {
                **{k: t[k] for k in KEYS},
                "fault": t["fault"],
                "complete": int(len(x) == BEFORE + AFTER + 1),
                "step": step,
                "offset": step - int(t["effect_at"]),
                "z_mm": z,
                "gap_mm": gap,
                "next_grip_sign": command,
            }


def delay(t, values):
    point = int(t["effect_at"]) if t["effect_at"] else None
    gap = values[point][1] if point is not None else None
    later = values[point + AFTER][1] if point is not None and point + AFTER in values else None
    checked = point is not None and not int(t["fault"])
    in_range = gap is not None and 5 <= gap <= 75
    closed = later is not None and later < 5
    lifted = bool(int(t["lift"]))
    return {
        **{k: t[k] for k in KEYS},
        "fault": t["fault"],
        "effect_at": point,
        "gap_mm": gap,
        "gap_after_10_mm": later,
        "positive": int(checked),
        "in_range": int(in_range),
        "below_after_10": int(closed),
        "grasp": t["grasp"],
        "lift": t["lift"],
        "second_lift": t["second_lift"],
        "matches": int(checked and in_range and closed and not lifted),
    }


def emit(path, rows, save):
    content = io.StringIO(newline="")
    writer = csv.DictWriter(content, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = content.getvalue().encode()
    if save and not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    check.require(raw == path.read_bytes(), "same " + path.name)


def audit(results, trials, *, data=None, save=False):
    path = results / "hand_windows.csv"
    if data is None:
        data = {}
        for r in check.table(path):
            values = data.setdefault(r["record"], {})
            values[int(r["step"])] = [
                int(r["z_mm"]),
                int(r["gap_mm"]),
                int(r["next_grip_sign"]) if r["next_grip_sign"] else None,
            ]
    check.require(
        set(data) == {t["record"] for t in trials if t["effect_at"]}, "all later positives"
    )
    emit(path, list(windows(trials, data)), save)
    rows = [
        delay(t, data.get(t["record"], {}))
        for t in trials
        if (t["unit"], t["version"]) == SOURCE and t["stage"] in ("fork", "validation")
    ]
    check.require(
        Counter(r["stage"] for r in rows) == {"fork": 6, "validation": 12}, "all 18 observations"
    )
    emit(results / "delay.csv", rows, save)
    return rows, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    check.verify()
    results = HERE / "results"
    trials = check.table(results / "trials.csv")
    data = None
    if args.raw or args.save:
        data = {}

        def collect(t, item):
            if t["effect_at"]:
                data[t["record"]] = capture(t, item)

        check.raw(on_episode=collect)
    rows, values = audit(results, trials, data=data, save=args.save)
    print("Distinct windows", len(values))
    for stage in ("fork", "validation"):
        sub = [r for r in rows if r["stage"] == stage]
        print(
            stage,
            len(sub),
            {
                k: sum(int(r[k]) for r in sub)
                for k in ("positive", "in_range", "below_after_10", "grasp", "lift", "matches")
            },
        )


if __name__ == "__main__":
    main()
