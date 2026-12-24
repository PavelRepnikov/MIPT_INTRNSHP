"""Check the supplementary wrist-camera records with the Python standard library."""

import argparse
import collections
import itertools
import lzma
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check, windows

VISION = "53f5065e999e995a1584e92befcb6eb17baa89899edc6d808a1c7493224d2221"
REASONS = {221: "crop", 230: "extent", 238: "plane", 248: "width", 257: "end", 260: "pose"}
PACK = "results/refit_records.json.xz"
CSV = "results/refits.csv"
require = check.require


def eligible(row):
    return row["task"] == "peg" and bool(row["track_peg_none"] or row["track_peg_value"])


def inputs(home=HERE):
    """Select by the measured calls, before inspecting any additional diagnostic."""
    base = home / "replay"
    meta = check.read(base / "physics.json")
    reach = base / "reach.csv"
    trials = home / "results/trials.csv"
    require(
        check.sha(trials.read_bytes()) == meta["binding"]["tables"]
        and check.sha(reach.read_bytes()) == meta["summary"]["reach"]
        and check.digest(check.read(home / "receipts/result.json")) == meta["binding"]["result"],
        "same trials and physics",
    )
    vision = home.parent / "evaluator/vision/peg.py"
    require(check.sha(vision.read_bytes()) == VISION, "tracker implementation and exit sites")
    rows = [r for r in check.table(reach) if eligible(r)]
    names = {r["record"] for r in rows}
    require(
        rows and len(names) == len(rows) and all(r["status"] == "matched" for r in rows),
        "unique eligible matched recordings",
    )
    return names, {
        "physics": check.digest(meta),
        "vision": VISION,
        "scope": check.sha((home / "REFIT_RU.md").read_bytes()),
        "runner": check.sha((home / "refit_run.py").read_bytes()),
        "reader": check.sha((home / "refits.py").read_bytes()),
        "recordings": check.digest(sorted(names)),
        "count": len(names),
    }


def calls(trial, trace, events):
    """Require the first replay's completed returns on every accepted observation."""
    require(trace["status"] == "matched" and events, "applicable trace")
    n = int(trial["steps"])
    pending = iter(events)
    event = next(pending)
    first = None
    changes = trace["changes"]
    require(changes and changes[0][0] == 0, "initial camera interval")
    for pos, (start, encoded) in enumerate(changes):
        stop = changes[pos + 1][0] if pos + 1 < len(changes) else n
        mask = int(encoded, 16) >> 108
        require(0 <= start < stop <= n and mask < 4096, "camera interval")
        expected = (mask >> 2) & 3
        for step in range(start, stop):
            flags = count = 0
            while event is not None and event[0] == step:
                count += 1
                require(
                    len(event) == 4 and all(type(x) is int for x in event) and count <= 2,
                    "ordered bounded calls",
                )
                _, packed, points, kept = event
                line = packed & 511
                equality = (packed >> 9) & 7
                at = (packed >> 12) - 1
                require(
                    line in REASONS
                    and 0 <= kept <= points <= 256**2
                    and (kept < 100) == (line == 221),
                    "refit exit and spatial filter",
                )
                require(
                    (at == -1 and not equality and first is None)
                    or (
                        0 <= at <= step
                        and (first == at or (first is None and at == step and mask & 2))
                    ),
                    "first public pose",
                )
                require(not equality & 2 or equality & 1, "pose implies same center")
                if at >= 0:
                    first = at
                flags |= 2 if line == 260 else 1
                yield {
                    **{k: trial[k] for k in windows.KEYS},
                    "step": step,
                    "call": count,
                    "at_L": int(str(step) == trial["effect_at"]),
                    "first_pose": at if at >= 0 else None,
                    "same_center": int(bool(equality & 1)) if at >= 0 else None,
                    "same_pose": int(bool(equality & 2)) if at >= 0 else None,
                    "same_half": int(bool(equality & 4)) if at >= 0 else None,
                    "points": points,
                    "kept": kept,
                    "line": line,
                    "exit": REASONS[line],
                }
                event = next(pending, None)
            require(flags == expected, "tracker return mask on each observation")
            if mask & 2 and first is None:
                first = step
    require(event is None, "no unaligned calls")


def audit(home=HERE, *, save=False):
    names, binding = inputs(home)
    path = home / PACK
    require(not path.is_symlink() and path.stat().st_size <= 4 * 1024**2, "record pack")
    with lzma.open(path, "rb") as stream:
        raw = stream.read(24 * 1024**2)
        require(not stream.read(1), "record pack size")
    packet = check.signed(raw)
    require(packet["binding"] == binding and set(packet["data"]) == names, "refit bindings")
    times = packet["timing"]
    require(
        not times["running"] and math.isfinite(times["active_s"]) and times["active_s"] >= 0,
        "completed session",
    )
    eligible_trials = [
        r
        for r in check.table(home / "results/trials.csv")
        if r["distinct"] == "1" and r["outcome"] != "interrupted"
    ]
    base = home / "replay"
    meta = check.read(base / "physics.json")
    rows = []
    for trial, key, detail in check.batches(base, "physics", meta, eligible_trials):
        if key in names:
            record = packet["data"].pop(key)
            require(
                trial["task"] == "peg"
                and record["status"] == "matched"
                and trial["motion"] == record["motion"]
                and trial["states"] == record["states"]
                and record["frames"] == detail["frames"]
                and math.isfinite(record["seconds"])
                and record["seconds"] >= 0,
                "identical observations of recorded actions",
            )
            rows.extend(calls(trial, detail["reach"], record["events"]))
    require(not packet["data"], "all applicable episodes")
    windows.emit(home / CSV, rows, save)
    return rows, times


def summarize(rows):
    by_trial = {name: list(group) for name, group in itertools.groupby(rows, lambda r: r["record"])}
    require(sum(map(len, by_trial.values())) == len(rows), "contiguous records")
    return {
        "episodes": len(by_trial),
        "with_pose": sum(any(e["exit"] == "pose" for e in events) for events in by_trial.values()),
        "calls": len(rows),
        "exits": dict(collections.Counter(r["exit"] for r in rows)),
        "at_L": dict(collections.Counter(r["exit"] for r in rows if r["at_L"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    rows, times = audit(save=args.save)
    print(summarize(rows), times)


if __name__ == "__main__":
    main()
