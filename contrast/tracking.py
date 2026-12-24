"""Summarize measured camera returns without counting calls as independent episodes."""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check, refits, windows

CSV = "results/tracking.csv"


def counts(rows):
    """Report each exit per call, step and episode. The latter two can overlap."""

    def measure(prefix, group):
        return {
            prefix + "calls": len(group),
            prefix + "steps": len({(r["record"], r["step"]) for r in group}),
            prefix + "episodes": len({r["record"] for r in group}),
        }

    result = measure("", rows)
    for reason in refits.REASONS.values():
        result.update(measure(reason + "_", [r for r in rows if r["exit"] == reason]))
    check.require(
        sum(result[k + "_calls"] for k in refits.REASONS.values()) == len(rows),
        "known return sites",
    )
    sparse = [r for r in rows if r["points"] < 100]
    cropped = [r for r in rows if r["points"] >= 100 and r["kept"] < 100]
    check.require(
        len(sparse) + len(cropped) == result["crop_calls"]
        and all(r["exit"] == "crop" for r in sparse + cropped),
        "spatial filter split",
    )
    result.update(measure("sparse_", sparse))
    result.update(measure("cropped_", cropped))
    result.update(measure("empty_crop_", [r for r in cropped if r["kept"] == 0]))
    return result


def group(rows, reply):
    """Keep absent references separate from known poses that differ."""
    subset = [r for r in rows if (r["unit"], r["version"].split(".")[0]) == reply]
    for name, pool in (("all", rows), ("reply46", subset)):
        for period, entries in (("all", pool), ("at_L", [r for r in pool if r["at_L"]])):
            for pose, keep in (
                ("all", entries),
                ("same", [r for r in entries if r["same_pose"] == 1]),
                ("different", [r for r in entries if r["same_pose"] == 0]),
                ("unknown", [r for r in entries if r["same_pose"] is None]),
            ):
                yield {"programs": name, "period": period, "pose": pose, **counts(keep)}


def summarize(home, rows, *, save=False):
    calls = check.table(home / "results/calls.csv")
    (reply,) = [r for r in calls if r["slot"] == "46"]
    check.require(
        (reply["case"], reply["name"], reply["task"]) == ("1", "E", "peg"), "example identity"
    )
    output = list(group(rows, (reply["unit"], reply["name"])))
    windows.emit(home / CSV, output, save)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    rows, _ = refits.audit()
    for r in summarize(HERE, rows, save=args.save):
        if r["pose"] == "all":
            print(
                r["programs"],
                r["period"],
                r["calls"],
                "returns in",
                r["episodes"],
                "episodes",
                r["pose_calls"],
                "with pose",
            )


if __name__ == "__main__":
    main()
