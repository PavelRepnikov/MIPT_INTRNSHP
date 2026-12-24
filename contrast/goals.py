"""Reconstruct the native predicates and the next gripper command on a common time axis."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check

require = check.require
SPECIAL = "all_only_free_cap"


def selected(home=HERE):
    """The one recorded trajectory with all tests true except release of the cap."""
    path = home / "replay/geometry.csv"
    physics = check.read(home / "replay/physics.json")
    require(check.sha(path.read_bytes()) == physics["table"], "geometry table")
    rows = [r for r in check.table(path) if r[SPECIAL]]
    require(len(rows) == 1 and rows[0]["task"] == "assembly", "unique cap illustration")
    return rows[0]


def segments(seq, start=0):
    out = []
    for i, v in enumerate(seq, start):
        if not out or out[-1][1] != v:
            out.append([i, v])
    return out


def mask(task, v):
    if task == "peg":
        require(len(v) == 3, "three peg predicates")
        return (v[0] <= 0) | ((v[1] <= 0) << 1) | ((v[2] <= 0) << 2)
    require(
        task == "assembly" and len(v) == 5 and all(type(x) is bool for x in v[3:]),
        "five assembly predicates",
    )
    return (v[0] < 0) | ((v[1] < 0) << 1) | ((v[2] < 0) << 2) | (v[3] << 3) | (v[4] << 4)


def lifts(task, frames):
    """Emit first-object and cap lift bits on post-action observations."""
    names = check.TAGS[task]
    first = 1 << names.index("lifted" if task == "peg" else "piece_1_lifted")
    second = (1 << names.index("piece_2_lifted")) if task == "assembly" else 0
    return segments((int(bool(b & first)) + 2 * bool(b & second) for b in frames), 1)


def observe(t, data):
    """Truth is available only after actions 1..n. A code trace describes input 0..n-1."""
    n = int(t["steps"])
    values = data["values"]
    complete = 7 if t["task"] == "peg" else 31
    require(len(values) == n, "post-action values")
    goals = segments((mask(t["task"], v) for v in values), 1)
    times = [s for s, b in goals if b == complete]
    require(times == ([n] if int(t["success"]) else []), "native end")
    trace = data.get("reach", {})
    reach = []
    if trace.get("status") == "matched":
        for i, h in trace["changes"]:
            bits = format(int(h, 16) & ((1 << 108) - 1), "x")
            if not reach or reach[-1][1] != bits:
                reach.append([i, bits])
        require((not n and not reach) or (n and reach and reach[0][0] == 0), "initial interval")
    return goals, reach


def controls(item):
    """Sign of the last action dimension, without a fictitious terminal action."""
    return segments(int(a[-1] > 0) - int(a[-1] < 0) for a in item["episode"]["actions"])


def check_commands(trials, records):
    seen = set()
    for t in trials:
        if t["outcome"] == "interrupted" or t["distinct"] != "1":
            continue
        key = t["record"]
        seen.add(key)
        n = int(t["steps"])
        series = records[key]
        require(
            (not n and not series) or (n and series and series[0][0] == 0),
            "initial gripper command",
        )
        prev, old = -1, None
        for start, value in series:
            require(
                type(start) is int
                and prev < start < n
                and type(value) is int
                and value in (-1, 0, 1)
                and value != old,
                "canonical gripper changes",
            )
            prev, old = start, value
    require(set(records) == seen, "complete gripper data")


def audit(home=HERE, *, actual=None, save=False):
    path = home / "results/gripper.json"
    result = check.digest(check.read(home / "receipts/result.json"))
    if actual is not None:
        packet = {"result": result, "signs": actual}
        wire = (
            json.dumps(
                {**packet, "checksum": check.digest(packet)},
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode()
            + b"\n"
        )
        if save and not path.exists():
            with path.open("xb") as f:
                f.write(wire)
        require(wire == path.read_bytes(), "same projected commands")
    data = check.read(path)
    require(data["result"] == result, "recorded result")
    check_commands(check.table(home / "results/trials.csv"), data["signs"])
    return data["signs"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    check.verify()
    actual = None
    if args.save or args.raw:
        actual = {}

        def collect(t, item):
            actual[t["record"]] = controls(item)

        check.raw(on_episode=collect)
    rows = audit(actual=actual, save=args.save)
    print("Gripper sequences", len(rows), "intervals", sum(map(len, rows.values())))


if __name__ == "__main__":
    main()
