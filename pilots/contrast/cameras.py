"""Relate recorded camera helper returns to the program's own trigger and later check."""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check, windows

METHODS = ("landmarks", "track_peg", "track_piece", "hook", "point_cloud", "box_pose")
SCOPES = ("episode", "at_R", "after_R", "at_L")


def describe(bits):
    if bits is None:
        return ""
    entries = []
    for i, method in enumerate(METHODS):
        value = (bits >> (2 * i)) & 3
        if value:
            entries.append(method + "=" + ("", "None", "value", "both")[value])
    return " ".join(entries) or "-"


def observation(t, trace):
    row = {k: t[k] for k in (*windows.KEYS, "steps", "fault", "run_at", "effect_at")}
    row["observer"] = trace["status"]
    flags = dict.fromkeys(SCOPES)
    n = int(t["steps"])
    if trace["status"] == "matched" and n:
        changes = trace["changes"]
        check.require(changes and changes[0][0] == 0, "initial camera interval")
        run = int(t["run_at"]) if t["run_at"] != "" else None
        later = int(t["effect_at"]) if t["effect_at"] != "" else None
        check.require(run is None or 0 <= run < n, "trigger time")
        check.require(later is None or run is not None and run < later < n, "delayed check")
        # A mask denotes returns on each individual observation until the next change.
        for j, (start, encoded) in enumerate(changes):
            end = n if j + 1 == len(changes) else changes[j + 1][0]
            mask = int(encoded, 16) >> 108
            check.require(start < end <= n and mask < 4096, "camera interval")
            flags["episode"] = (flags["episode"] or 0) | mask
            if run is not None:
                if start <= run < end:
                    flags["at_R"] = mask
                if end > run + 1:
                    flags["after_R"] = (flags["after_R"] or 0) | mask
            if later is not None and start <= later < end:
                flags["at_L"] = mask
    return {**row, **{k: describe(v) for k, v in flags.items()}}


def audit(home=HERE, *, save=False, on_physics=None):
    rows = []

    def collect(trial, detail):
        if on_physics:
            on_physics(trial, detail)
        if "reach" in detail:
            rows.append(observation(trial, detail["reach"]))

    repeats = check.replays(home, on_physics=collect)
    windows.emit(home / "results/cameras.csv", rows, save)
    return repeats, {r["record"]: [r[k] for k in SCOPES] for r in rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    _, observations = audit(save=args.save)
    print("New program replays", len(observations))


if __name__ == "__main__":
    main()
