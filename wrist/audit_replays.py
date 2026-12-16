"""Independent checks for the public replay and sensor tables, without a simulator."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from statistics import median

from .audit_tables import summary
from .check import TASK, equal, read, require


def position(row):
    return row["job"], row["slot"], row["scene"]


def error(row, peers):
    """Use only the other scenes of this proposal for the constant offset."""
    if row["reason"] != "measured":
        require(
            all(not row[f"{k}_mm"] for k in ("wrist", "rigid", "constant", "delta_y", "delta_z")),
            "unavailable camera reading",
        )
        return
    bias, delta = [], []
    for axis in ("y", "z"):
        bias.append(float(row[f"rigid_{axis}_mm"]) - float(row[f"actual_{axis}_mm"]))
        delta.append(float(row[f"delta_{axis}_mm"]))
    estimates = {
        "rigid": math.hypot(*bias),
        "wrist": math.hypot(bias[0] + delta[0], bias[1] + delta[1]),
        "size": math.hypot(*delta),
    }
    others = [p for p in peers if p["scene"] != row["scene"] and p["reason"] == "measured"]
    if others:
        correction = [median(float(p[f"delta_{a}_mm"]) for p in others) for a in ("y", "z")]
        estimates["constant"] = math.hypot(bias[0] + correction[0], bias[1] + correction[1])
    else:
        require(not row["constant_mm"], "single-scene calibration")
    for name, value in estimates.items():
        # The four input coordinates and the derived distances have six decimal places.
        require(abs(value - float(row[name + "_mm"])) <= 0.000002, "tip error " + name)


def calibration(rows, stats):
    require(stats["episodes"] == len(rows), "sensor coverage")
    require(stats["reasons"] == Counter(r["reason"] for r in rows), "sensor availability")
    complete = [r for r in rows if r["constant_mm"]]
    require(len(complete) == stats["comparable"], "common calibration sample")
    names = ("rigid", "wrist", "constant")
    values = {k: [float(r[k + "_mm"]) for r in complete] for k in names}
    for key, data in values.items():
        expected = median(data) if data else None
        require(stats["median"][key + "_mm"] == expected, "median " + key)
    for a, b in (("wrist", "rigid"), ("constant", "rigid"), ("wrist", "constant")):
        wins = sum(x < y for x, y in zip(values[a], values[b], strict=True))
        require(stats[a + "_better_than_" + b] == wins, "paired accuracy")


def observations(slots, samples, rows, info):
    anchors = {(j, s["anchor"]) for (j, _), s in slots.items() if s["added"] == "True"}
    peers = defaultdict(list)
    for r in rows:
        peers[position(r)[:2]].append(r)
    require(Counter(map(position, samples)) == Counter(map(position, rows)), "sensor census")
    require(len({r["search_record"] for r in rows}) == len(samples), "sensor records")
    by_scene = {position(r): r for r in rows}
    seen = set()
    for sample in samples:
        key = position(sample)
        row = by_scene[key]
        pair = slots[key[:2]]["policy"], key[2]
        require(
            row["policy"] == pair[0]
            and row["entry"] == sample["tick"]
            and row["reason"] == sample["reason"]
            and row["anchor_shown"] == str(key[:2] in anchors)
            and row["first"] == str(pair not in seen),
            "camera assignment",
        )
        seen.add(pair)
        if row["reason"] == "measured":
            for axis in ("y_mm", "z_mm"):
                equal(round(float(sample[axis]), 6), float(row["delta_" + axis]), "feedback")
        error(row, peers[key[:2]])
    sets = info["calibration"]
    calibration(rows, sets["all"])
    calibration([r for r in rows if r["first"] == "True"], sets["distinct"])
    calibration([r for r in rows if r["anchor_shown"] == "True"], sets["shown"])
    require(sum(int(r["steps"]) for r in rows) == info["replay_actions"], "replayed actions")


def accounts(rows, stats):
    unique = [r for r in rows if r["first"] == "True"]
    changes = [r for r in rows if r["native_changed"] == "True"]
    require(
        len(unique) == stats["executions_reserved"]
        and sum(bool(r["after"]) for r in unique) == stats["executions_completed"]
        and sum(int(r["after_steps"] or 0) for r in unique) == stats["actions"]
        and len(rows) == stats["comparisons"]
        and Counter(r["classification"] for r in rows) == stats["classifications"]
        and len(changes) == stats["native_changed"]
        and len({r["key"] for r in changes}) == stats["unique_native_changed"]
        and sum(r["before"] == "success" for r in changes) == stats["original_only_wins"]
        and sum(r["after"] == "success" for r in changes) == stats["repeat_only_wins"],
        "independent replay counts",
    )


def comparisons(rows, expected, info):
    fresh = {}
    require(Counter(r["original"] for r in rows) == Counter(expected.keys()), "replay census")
    for r in rows:
        which, policy, scene, before, steps = expected[r["original"]]
        raw = json.dumps([which, TASK, policy, int(scene)], separators=(",", ":")).encode()
        key = hashlib.sha256(raw).hexdigest()
        require(
            [r[k] for k in ("key", "stage", "policy", "scene", "before", "before_steps")]
            == [key, which, policy, scene, before, steps],
            "replayed input",
        )
        require(r["first"] == str(key not in fresh), "replay multiplicity")
        record = r["fresh_identity"], r["after"], r["after_steps"]
        require(fresh.setdefault(key, record) == record, "conflicting rerun")
        change = str((before == "success") != (r["after"] == "success")) if r["after"] else ""
        require(change == r["native_changed"], "success change")
        if not r["after"]:
            allowed = {"missing"}
            require(record == ("", "", ""), "missing replay")
        elif r["fresh_identity"] == r["original_identity"]:
            allowed = {"exact"}
            require((before, steps) == record[1:], "exact replay")
        else:
            allowed = {"runtime", "unexplained"}
        require(r["classification"] in allowed, "replay classification")
    accounts(rows, info["reruns"])
    for stage in ("search", "validation", "test"):
        accounts([r for r in rows if r["stage"] == stage], info["stages"][stage])


def verify(root):
    main = root / "results"
    folder = root / "replication"
    info = summary(folder)
    slots = {(s["job"], s["slot"]): s for s in read(main / "slots.csv")}
    samples = read(main / "samples.csv")
    readings = read(folder / "results" / "readings.csv")
    observations(slots, samples, readings, info)
    steps = {position(r): r["steps"] for r in readings}
    expected = {}
    for stage, items in (
        ("search", samples),
        ("validation", read(root / "detail" / "results" / "validation.csv")),
        ("test", read(main / "trials.csv")),
    ):
        for r in items:
            if r["outcome"] in ("interrupted", "empty"):
                continue
            job, slot, scene = position(r)
            prefix = f"{stage}/{job}/"
            if stage == "search":
                prefix += f"slots/{int(slot):04d}/"
            elif stage == "validation":
                prefix += r["checkpoint"] + "/"
            n = steps[position(r)] if stage == "search" else r["steps"]
            expected[prefix + scene + ".json"] = (
                stage,
                slots[job, slot]["policy"],
                scene,
                r["outcome"],
                n,
            )
    comparisons(read(folder / "results" / "comparisons.csv"), expected, info)
    return {
        "sensor_replays": len(readings),
        "distinct_reruns": info["reruns"]["executions_reserved"],
        "success_changes": info["reruns"]["native_changed"],
    }
