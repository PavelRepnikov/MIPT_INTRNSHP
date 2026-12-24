"""Portable check of peg head trajectories on the original faults and insertions."""

import csv
import hashlib
import io
import json
import lzma
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROLES = ("parent", "subset", "full", "other")
GROUPS = {("0", "0"): "neither", ("0", "1"): "square", ("1", "0"): "default", ("1", "1"): "both"}
FAULTS = {"policy_error", "policy_timeout", "invalid_action"}


def require(condition, label):
    if not condition:
        raise ValueError(f"Case distance check failed for {label}")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select(root=HERE):
    """Eligibility depends on the original program alone."""
    report = json.loads((root / "results/summary.json").read_bytes())
    path = root / "results/episodes.csv.xz"
    require(sha(path) == report["episodes_sha256"], "case assessment")
    panels = {role: [] for role in ROLES}
    with lzma.open(path, "rt", newline="") as stream:
        for record in csv.DictReader(stream):
            panels[record["role"]].append(record)
    with (root / "sensors/replication.csv").open(newline="") as stream:
        sensors = list(csv.DictReader(stream))
    result = {}
    for i, (frame, *rows) in enumerate(zip(sensors, *panels.values(), strict=True), 1):
        require(
            all(
                str(i) == r["index"] == frame["index"]
                and r["scene"] == frame["scene"]
                and r["reset"] == frame["reset"]
                and r["outcome"] != "interrupted"
                for r in rows
            ),
            "matched start",
        )
        original = rows[0]["outcome"]
        if original != "success" and original not in FAULTS:
            continue
        group = GROUPS[frame["target"], frame["square"]]
        for r in rows:
            key = f"{i:04d}-{r['role']}"
            result[key] = {**r, "before": original, "estimates": group}
    baseline = report["programs"]["parent"]
    require(
        len(result) == len(ROLES) * (baseline["wins"] + baseline["faults"]),
        "all original faults and wins",
    )
    return result


def measure(row, trace):
    """First minimum in full precision. Only the displayed distances are rounded."""
    r, h = trace["radius"], trace["half"]
    points = trace["xyz_m"]
    require(
        trace["original"] == row["record"] and 0 < r < h and len(points) == int(row["steps"]) > 0,
        "recorded commands",
    )
    depth = transverse = False
    wins, distances, entered = [], [], None
    for i, (x, y, z) in enumerate(points, 1):
        require(all(math.isfinite(v) for v in (x, y, z)), "finite coordinates")
        offsets = (max(0.0, -0.015 - x), max(0.0, abs(y) - r), max(0.0, abs(z) - r))
        distance = math.hypot(*offsets)
        distances.append((distance, offsets))
        if not distance:
            wins.append(i)
        depth |= offsets[0] == 0
        if offsets[1] == offsets[2] == 0:
            transverse = True
            if entered is None and x >= -h:
                entered = i
    success = row["outcome"] == "success"
    require(wins == ([len(points)] if success else []), "insertion command")
    require(entered == trace["entered"], "aperture entry")
    k = min(range(len(distances)), key=lambda j: distances[j][0])
    distance, offsets = distances[k]
    return {
        **{
            k: row[k] for k in ("index", "scene", "role", "estimates", "before", "outcome", "steps")
        },
        "entered": entered,
        "any_depth": int(depth),
        "any_transverse": int(transverse),
        "separate": int(depth and transverse and not success),
        "nearest_step": k + 1,
        "nearest_mm": round(1000 * distance, 9),
        **{
            axis + "_mm": round(1000 * v, 9)
            for axis, v in zip(("depth", "lateral", "vertical"), offsets, strict=True)
        },
    }


def describe(rows):
    misses = [r["nearest_mm"] for r in rows if r["outcome"] != "success"]
    return {
        "starts": len(rows),
        "entered": sum(r["entered"] is not None for r in rows),
        "wins": len(rows) - len(misses),
        **{key: sum(r[key] for r in rows) for key in ("any_depth", "any_transverse", "separate")},
        "without_insertion": len(misses),
        "miss_min_mm": min(misses, default=None),
        "miss_median_mm": median(misses) if misses else None,
        "miss_max_mm": max(misses, default=None),
    }


def derive(selected, packets):
    require(set(packets) == set(selected), "trajectory coverage")
    rows = []
    for key, source in selected.items():
        trace = packets[key]
        parent = key.split("-")[0] + "-parent"
        original, base = selected[parent], packets[parent]
        require(all(trace[k] == base[k] for k in ("radius", "half")), "fixed object dimensions")
        if source["role"] == "subset" and original["outcome"] in FAULTS:
            n = int(original["steps"])
            require(
                source["prefix"] == original["motion"]
                and int(source["steps"]) > n
                and trace["xyz_m"][:n] == base["xyz_m"],
                "continued physical prefix",
            )
        rows.append(measure(source, trace))
    faults = [r for r in rows if r["before"] in FAULTS]
    groups = {"faults": faults, "wins": [r for r in rows if r["before"] == "success"]}
    for flag in GROUPS.values():
        groups["faults_" + flag] = [r for r in faults if r["estimates"] == flag]
    return rows, {
        "recordings": len(rows),
        "commands": sum(int(r["steps"]) for r in rows),
        "groups": {
            name: {role: describe([r for r in group if r["role"] == role]) for role in ROLES}
            for name, group in groups.items()
        },
    }


def table(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


def verify(root=HERE, directory=HERE / "approach"):
    file = directory / "coordinates.json.xz"
    summary = json.loads((directory / "summary.json").read_bytes())
    require(sha(file) == summary["coordinates_sha256"], "coordinates")
    with lzma.open(file) as stream:
        rows, result = derive(select(root), json.load(stream))
    require(
        table(rows) == (directory / "episodes.csv").read_bytes()
        and {**result, "coordinates_sha256": sha(file)} == summary,
        "distance tables",
    )
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
