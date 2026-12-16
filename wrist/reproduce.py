"""Preserve and check replay evidence without changing a pilot outcome."""

import argparse
import json
import lzma
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from evaluator import simulator as sim
from report import diagnostics, peg_signal, repeatability
from report.replay import fingerprint
from search import logs
from search.resets import MAX_ROUNDED_CHANNELS
from study import design

from . import capture, protocol, recheck, repeat, runner


def packets(cases, file, cache=None):
    if cache is not None:
        if {p.stem for p in cache.glob("*.json")} != set(cases):
            raise ValueError(f"Incomplete replay cache for {file.name}")
        data = {k: logs.read(cache / f"{k}.json") for k in cases}
        with lzma.open(file, "xt", preset=3) as stream:
            json.dump(data, stream, separators=(",", ":"), allow_nan=False)
    with lzma.open(file, "rt") as stream:
        saved = json.load(stream)
    if list(saved) != list(cases) or (cache is not None and saved != data):
        raise ValueError("Unexpected replay set or order")
    return saved


def check_run(key, case, packet, root):
    """The same rerun is checked against every corresponding original."""
    if "pending" in packet and packet != {"pending": key}:
        raise ValueError("Different interrupted replay")
    fresh = None
    if "pending" not in packet:
        fresh = repeat.restore(logs.read(case.paths[0]), packet)
        ep = fresh["episode"]
        if (
            ep["task"] != sim.PEG
            or ep["seed"] != case.scene
            or fresh["policy"] != case.policy
            or fresh["success"] != (ep["outcome"] == "success")
            or not 0 <= fresh["capture"]["rounded_channels"] <= MAX_ROUNDED_CHANNELS
            or len(ep["actions"]) + 1 != len(ep["state_hashes"])
        ):
            raise ValueError("Invalid replay identity, outcome, reset or states")
        if case.stage == "search":
            capture.verify_entry(fresh)
    for i, path in enumerate(case.paths):
        original = logs.read(path)
        a = original["episode"]
        b = fresh["episode"] if fresh else {}
        if a["seed"] != case.scene or original["policy"] != case.policy:
            raise ValueError("Original has the wrong scene or policy")
        yield {
            "stage": case.stage,
            "key": key,
            "original": path.relative_to(root).as_posix(),
            "policy": case.policy,
            "scene": case.scene,
            "first": i == 0,
            "original_identity": fingerprint(original),
            "fresh_identity": fingerprint(fresh) if fresh else None,
            "classification": repeatability.compare(original, fresh) if fresh else "missing",
            "before": a["outcome"],
            "after": b.get("outcome"),
            "before_steps": len(a["actions"]),
            "after_steps": len(b["actions"]) if fresh else None,
            "elapsed_s": b.get("elapsed_s") if i == 0 else None,
            "native_changed": original["success"] != fresh["success"] if fresh else None,
        }


def history(plan, root):
    rows = {}
    anchors = set()
    for job in design.jobs(plan):
        for slot in range(1, job.slots + 1):
            folder = logs.folder(root / "search" / job.key, slot)
            decision = logs.read(folder / "decision.json")
            edit = decision.get("edit", {})
            if job.condition == "wrist" and edit.get("allowed") == "place":
                anchors.add((job.key, edit["anchor"]))
            for trial in decision["trials"]:
                key = folder / f"{trial['seed']}.json"
                rows[key] = (job, slot, capture.decode(trial[capture.FIELD]))
    return rows, anchors


def observations(cases, data, root, plan):
    decisions, anchors = history(plan, root)
    seen = set()
    rows = []
    for key, case in cases.items():
        (path,) = case.paths
        job, slot, online = decisions.pop(path)
        first = logs.read(path)
        saved = data[key]
        sample = saved["sample"]
        if (
            saved["record"] != key
            or logs.digest(first) != key
            or capture.verify_entry(first) != online
            or online != recheck.projected(sample)
        ):
            raise ValueError("Inconsistent action replay or public measurement")
        row = peg_signal.describe(first, sample)
        pair = case.policy, case.scene
        offset = sample.get("reference", {}).get("offset", [None, None])
        rigid = sample.get("rigid", {}).get("offset", [None, None])
        rows.append(
            {
                "job": job.key,
                "rep": job.repetition,
                "arm": job.condition,
                "slot": slot,
                "search_record": key,
                "steps": len(first["episode"]["actions"]),
                "elapsed_s": sample["elapsed_s"],
                "first": pair not in seen,
                "anchor_shown": (job.key, slot) in anchors,
                **row,
                "rigid_y_mm": rigid[0],
                "rigid_z_mm": rigid[1],
                "actual_y_mm": offset[0],
                "actual_z_mm": offset[1],
            }
        )
        seen.add(pair)
    if decisions:
        raise ValueError("Missing action replays")
    calibrate(rows)
    return rows


def calibrate(rows):
    by_slot = defaultdict(list)
    for row in rows:
        by_slot[row["job"], row["slot"]].append(row)
    for group in by_slot.values():
        for row in group:
            row["constant_mm"] = None
            if row["reason"] != "measured":
                continue
            others = [r for r in group if r["scene"] != row["scene"] and r["reason"] == "measured"]
            if others:
                adjusted = [
                    row[f"rigid_{k}_mm"] + median(r[f"delta_{k}_mm"] for r in others)
                    for k in ("y", "z")
                ]
                row["constant_mm"] = round(
                    math.dist(adjusted, [row["actual_y_mm"], row["actual_z_mm"]]), 6
                )


def calibration(rows):
    common = [r for r in rows if r["constant_mm"] is not None]
    medians = {}
    for field in ("rigid_mm", "wrist_mm", "constant_mm"):
        medians[field] = median(r[field] for r in common) if common else None
    return {
        "episodes": len(rows),
        "reasons": dict(Counter(r["reason"] for r in rows)),
        "comparable": len(common),
        "median": medians,
        "wrist_better_than_rigid": sum(r["wrist_mm"] < r["rigid_mm"] for r in common),
        "wrist_better_than_constant": sum(r["wrist_mm"] < r["constant_mm"] for r in common),
        "constant_better_than_rigid": sum(r["constant_mm"] < r["rigid_mm"] for r in common),
    }


def comparisons(rows):
    unique = [r for r in rows if r["first"]]
    return {
        "executions_reserved": len(unique),
        "executions_completed": sum(r["after"] is not None for r in unique),
        "actions": sum(r["after_steps"] or 0 for r in unique),
        "elapsed_s_sum": sum(r["elapsed_s"] or 0 for r in unique),
        "comparisons": len(rows),
        "classifications": dict(Counter(r["classification"] for r in rows)),
        "native_changed": sum(r["native_changed"] is True for r in rows),
        "unique_native_changed": len({r["key"] for r in rows if r["native_changed"]}),
        "original_only_wins": sum(
            bool(r["native_changed"]) and r["before"] == "success" for r in rows
        ),
        "repeat_only_wins": sum(
            bool(r["native_changed"]) and r["after"] == "success" for r in rows
        ),
    }


def derive(root, plan, evidence, out, *, cache=None):
    if cache is not None:
        evidence.mkdir(parents=True)
    records, sensors = [], []
    for stage in repeat.STAGES:
        cases = repeat.catalogue(root, plan, stage)
        items = packets(cases, evidence / f"{stage}.json.xz", cache / stage if cache else None)
        if stage == "observer":
            sensors = observations(cases, items, root, plan)
        else:
            for k, case in cases.items():
                records.extend(check_run(k, case, items[k], root))
        print("Verified", stage, len(items), "replays", flush=True)
    stages = ("search", "validation", "test")
    if len(sensors) != sum(r["stage"] == "search" for r in records):
        raise ValueError("Missing search observations")
    summary = {
        "requests": 0,
        "calibration": {
            "all": calibration(sensors),
            "distinct": calibration([r for r in sensors if r["first"]]),
            "shown": calibration([r for r in sensors if r["anchor_shown"]]),
        },
        "replay_actions": sum(r["steps"] for r in sensors),
        "replay_elapsed_s_sum": sum(r["elapsed_s"] for r in sensors),
        "reruns": comparisons(records),
        "stages": {s: comparisons([r for r in records if r["stage"] == s]) for s in stages},
    }
    out.mkdir(parents=True)
    diagnostics._csv(out / "readings.csv", sensors)
    diagnostics._csv(out / "comparisons.csv", records)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(summary["reruns"]["classifications"])
    return summary


def verify(root, plan, out):
    from report.release import same_directory

    with tempfile.TemporaryDirectory() as work:
        new = Path(work) / "results"
        summary = derive(root, plan, out / "evidence", new)
        same_directory(out / "results", new)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=repeat.PROTOCOL)
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument(
        "--save", type=Path, help="Cache to encode. Omit for read-only verification."
    )
    args = parser.parse_args()
    root = args.rehearsal or protocol.ROOT
    data = runner.run("test", demo_root=args.rehearsal, audit=True)
    plan = data["manifest"]["identity"]["plan"]
    if args.save:
        if args.rehearsal and args.out.resolve().is_relative_to(protocol.HERE):
            raise ValueError("Keep rehearsal outputs separate")
        derive(root, plan, args.out / "evidence", args.out / "results", cache=args.save)
    else:
        verify(root, plan, args.out)


if __name__ == "__main__":
    main()
