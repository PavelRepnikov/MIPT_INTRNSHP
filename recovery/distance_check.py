"""Independently check the peg head traces and summarize where progress stopped."""

import csv
import hashlib
import json
import lzma
import math
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ERRORS = {"policy_timeout", "policy_error", "invalid_action"}
GAPS = {"interrupted", "unavailable"}


def require(ok, label):
    if not ok:
        raise ValueError(f"Geometry check failed for {label}")


def read(path):
    item = json.loads(path.read_bytes())
    stamp = item.pop("checksum")
    data = json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    require(hashlib.sha256(data).hexdigest() == stamp, path.name)
    return item, stamp


def csv_rows(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def key(row, arm=None):
    return f"{int(row['slot']):04d}-{arm or row['arm']}-{row['scene']}"


def number(token):
    return float(token) if token else None


def measure(row, packet):
    r, h = packet["radius"], packet["half"]
    require(0 < r < h and len(packet["xyz_m"]) == int(row["steps"]), "input dimensions")
    gap, aligned, depth, transverse, successes = [], [], [], [], []
    for i, (x, y, z) in enumerate(packet["xyz_m"], 1):
        require(all(math.isfinite(a) for a in (x, y, z)), "finite position")
        distance = 1000 * math.dist(
            (x, y, z), (max(x, -0.015), max(-r, min(r, y)), max(-r, min(r, z)))
        )
        gap.append(distance)
        if x >= -0.015:
            depth.append(i)
        if abs(y) <= r and abs(z) <= r:
            transverse.append(i)
            if x >= -h:
                aligned.append(i)
        if distance == 0:
            successes.append(i)
    require(successes == ([len(gap)] if row["outcome"] == "success" else []), "insertion command")
    require((aligned[0] if aligned else None) == number(row["entered"]), "aperture command")
    flags = [depth, transverse, depth and transverse and not successes]
    require(
        all(
            int(bool(flag)) == int(row[k])
            for k, flag in zip(("any_depth", "any_transverse", "separate"), flags, strict=True)
        ),
        "separate criteria",
    )
    best = min(gap, default=None)
    expected = {
        "nearest_mm": best,
        "nearest_step": gap.index(best) + 1 if gap else None,
        "terminal_mm": gap[-1] if gap else None,
        "aligned_gap_mm": min((gap[i - 1] for i in aligned), default=None),
    }
    for k, value in expected.items():
        seen = number(row[k])
        require(
            seen == value
            or (
                seen is not None
                and value is not None
                and math.isclose(seen, value, rel_tol=0, abs_tol=1e-10)
            ),
            k,
        )
    return gap


def coverage(assessment, changes):
    actual = {key(r): r for r in assessment}
    included = {k for k, r in actual.items() if r["outcome"] == "success"}
    expected = {}
    for c in changes:
        parent, child = key(c, "parent"), key(c)
        require(
            c["before"] == actual[parent]["outcome"] and c["proposed"] == actual[child]["outcome"],
            "paired outcomes",
        )
        cleared = (
            c["gate"] == "adopt" and c["before"] in ERRORS and c["proposed"] not in ERRORS | GAPS
        )
        if cleared or c["proposed"] == "success":
            included.update([parent, child])
            expected[child] = parent, "cleared" if cleared else "win", c
    return actual, included, expected


def details(rows):
    inside = [r for r in rows if r["entered"]]
    result = {"aperture": len(inside), "by_pair": dict(Counter(r["pair"] for r in inside))}
    if inside:
        best = [int(r["nearest_step"]) for r in inside]
        result.update(
            median_entered=median(int(r["entered"]) for r in inside),
            median_nearest_step=median(best),
            best_at_horizon=best.count(100),
            median_terminal_mm=median(float(r["terminal_mm"]) for r in inside),
            median_aligned_mm=median(float(r["aligned_gap_mm"]) for r in inside),
            min_aligned_mm=min(float(r["aligned_gap_mm"]) for r in inside),
        )
    for kind in ("matched", "complete"):
        field = "matched_nearest_mm" if kind == "matched" else "nearest_mm"
        changes = [
            float(r["parent_nearest_mm"]) - float(r[field])
            for r in rows
            if r["parent_nearest_mm"] and r[field]
        ]
        result[kind] = {
            "closer": sum(d > 0 for d in changes),
            "tied": changes.count(0),
            "farther": sum(d < 0 for d in changes),
            "over_1_mm": sum(d > 1 for d in changes),
            "over_10_mm": sum(d > 10 for d in changes),
        }
    return result


def verify(root=HERE):
    folder = root / "geometry"
    _, stamp = read(root / "assessment.json")
    proof, _ = read(folder / "manifest.json")
    data = folder / "trajectories.json.xz"
    require(
        proof["assessment"] == stamp
        and proof["sha256"] == hashlib.sha256(data.read_bytes()).hexdigest(),
        "trajectory digest",
    )
    with lzma.open(data) as stream:
        packets = json.load(stream)
    actual, included, expected = coverage(
        csv_rows(root / "results/assessment.csv"), csv_rows(root / "results/changes.csv")
    )
    rows = csv_rows(folder / "episodes.csv")
    trials = {key(r): r for r in rows}
    require(len(rows) == len(trials) and trials.keys() == included == packets.keys(), "coverage")
    distances = {}
    for k, row in trials.items():
        require(
            all(actual[k][f] == row[f] for f in ("pair", "index", "outcome", "steps", "entered")),
            "original observation",
        )
        distances[k] = measure(row, packets[k])
    paired = csv_rows(folder / "pairs.csv")
    for row in paired:
        child = row["revised"]
        parent, role, change = expected.pop(child)
        require(
            (parent, role) == (row["original"], row["role"])
            and all(row[k] == v for k, v in trials[child].items())
            and all(
                row[k] == change[k] for k in ("continuation", "suffix_arm_steps", "parent_steps")
            )
            and row["parent_nearest_mm"] == trials[parent]["nearest_mm"],
            "paired traces",
        )
        n = len(distances[parent])
        short = distances[child][:n]
        bound = min(short) if n and len(short) == n else None
        require(number(row["matched_nearest_mm"]) == bound, "matched distance")
        if int(row["continuation"]):
            require(packets[parent]["xyz_m"] == packets[child]["xyz_m"][:n], "identical prefix")
    require(not expected, "all pairs")
    summary = json.loads((folder / "summary.json").read_bytes())
    require(
        summary["assessment"] == stamp
        and summary["recordings"] == len(rows)
        and summary["actions"] == sum(map(len, distances.values()))
        and summary["outcomes"] == Counter(r["outcome"] for r in rows)
        and set(summary["cleared"]) == {"masked", "usual", "context"},
        "recording counts",
    )
    result = {}
    for arm, groups in summary["cleared"].items():
        require(set(groups) == {"all", "continued"}, "strata")
        subset = [r for r in paired if r["arm"] == arm and r["role"] == "cleared"]
        result[arm] = {}
        for label, group in groups.items():
            items = subset if label == "all" else [r for r in subset if r["continuation"] == "1"]
            report = result[arm][label] = details(items)
            inside = [r for r in items if r["entered"]]
            require(
                group["programs"] == len({r["slot"] for r in items})
                and group["entered_programs"] == len({r["slot"] for r in inside})
                and group["any_depth"] == sum(int(r["any_depth"]) for r in items)
                and group["any_transverse"] == sum(int(r["any_transverse"]) for r in items)
                and group["both_but_separate"] == sum(int(r["separate"]) for r in items)
                and group["neither"]
                == sum(r["any_depth"] == r["any_transverse"] == "0" for r in items),
                "alignment counts",
            )
            for metric, sample, field in (
                ("aligned_gap_mm", inside, "aligned_gap_mm"),
                ("entered_nearest_mm", inside, "nearest_mm"),
                ("nearest_mm", items, "nearest_mm"),
            ):
                numbers = [float(r[field]) for r in sample if r[field]]
                stats = {"count": len(numbers)}
                if numbers:
                    stats.update(min=min(numbers), median=median(numbers), max=max(numbers))
                require(stats == group[metric], "distance distribution")
            require(
                len(items) == group["starts"]
                and report["aperture"] == group["entered"]
                and all(
                    report[s][m] == group[s][m]
                    for s in ("matched", "complete")
                    for m in ("closer", "tied", "farther")
                ),
                "approach totals",
            )
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
