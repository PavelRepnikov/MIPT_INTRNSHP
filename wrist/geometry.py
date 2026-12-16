"""Replay sealed commands to measure tip motion. Never execute a candidate in this check."""

import argparse
import json
import lzma
import math
import multiprocessing as mp
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

from evaluator import recording
from evaluator import simulator as sim
from report import approach, diagnostics
from search import logs
from search.resets import MatchedStarts

from . import probe, protocol
from .check import read, require

HERE = protocol.HERE / "geometry"
STAGES = {"assessment": protocol.ROOT / "test", "removal": probe.ROOT / "development"}
_raw = None


def streams():
    """Trace identities agree with the movie index. Verify all recorded assignments."""
    primary = protocol.HERE / "results"
    selections = {r["job"]: r for r in read(primary / "runs.csv")}
    schedule = {r["policy"]: r for r in logs.read(probe.PLAN)["schedule"]}
    for stage, rows in (
        ("assessment", read(primary / "trials.csv")),
        ("removal", read(probe.HERE / "results" / "trials.csv")),
    ):
        for row in rows:
            if row["outcome"] in ("interrupted", "empty"):
                continue
            if stage == "assessment":
                policy = selections[row["job"]]["policy"]
                directory = STAGES[stage] / row["job"]
            else:
                policy = row["policy"]
                ref = schedule[policy]
                directory = STAGES[stage] / ref["job"] / str(ref["slot"])
            path = directory / (row["scene"] + ".json")
            episode, _ = recording.read(path, expected_policy=policy)
            require(
                episode.task == sim.PEG
                and episode.seed == int(row["scene"])
                and len(episode.actions) == int(row["steps"])
                and episode.outcome == row["outcome"],
                "geometry input",
            )
            key = logs.digest([episode.actions, episode.state_hashes, episode.reset_sensor_hash])
            yield (
                key,
                path,
                {
                    "stage": stage,
                    "rep": row.get("rep"),
                    "arm": row.get("arm"),
                    "job": row.get("job"),
                    "policy": policy,
                    "scene": episode.seed,
                    "outcome": episode.outcome,
                    "steps": len(episode.actions),
                    "trace": key,
                },
            )


class Trace(MatchedStarts):
    """The measured coordinates remain on the evaluator side of the replay."""

    def sample(self, info):
        radius = self.unwrapped.box_hole_radii.item()
        head = sim.array(info["peg_head_pos_at_hole"])[0]
        if (approach.gap_mm(head, radius) == 0) != bool(info["success"].item()):
            raise ValueError("Tip geometry disagrees with native success")
        require(round(radius * 1000, 6) == self.radius, "changing hole radius")
        self.tip.append([round(float(v) * 1000, 6) for v in head])

    def reset(self, **args):
        data = super().reset(**args)
        self.radius = round(self.unwrapped.box_hole_radii.item() * 1000, 6)
        self.tip = []
        self.sample(data[-1])
        return data

    def step(self, action):
        data = self.env.step(action)
        self.sample(data[-1])
        return data


def prepare():
    global _raw
    _raw = sim.make_env(sim.PEG, False)


def execute(item):
    key, stage, path, policy, out = item
    episode, meta = recording.read(path, expected_policy=policy)
    if logs.digest([episode.actions, episode.state_hashes, episode.reset_sensor_hash]) != key:
        raise ValueError("Input changed before replay")
    start = time.monotonic()
    env = Trace(_raw, STAGES[stage] / sim.PEG, replay=True)
    recording.replay(env, episode, meta)
    logs.write(
        out,
        {
            "trace": key,
            "scene": episode.seed,
            "radius": env.radius,
            "tip": env.tip,
            "elapsed_s": time.monotonic() - start,
        },
    )


def collect(items, cache, workers):
    cache.mkdir(parents=True, exist_ok=True)
    unique = {}
    for key, path, row in items:
        unique.setdefault(key, (key, row["stage"], path, row["policy"], cache / (key + ".json")))
    with logs.locked(cache):
        todo = [r for r in unique.values() if not r[-1].exists()]
        print(len(unique), "streams,", len(todo), "to replay", flush=True)
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=prepare
            ) as pool:
                for i, _ in enumerate(pool.map(execute, todo), 1):
                    if i % 100 == 0 or i == len(todo):
                        print(i, "of", len(todo), flush=True)
        return {key: logs.read(v[-1]) for key, v in unique.items()}


def coordinates(point, radius):
    x, y, z = point
    depth = max(0.0, -15 - x)
    transverse = math.hypot(max(0.0, abs(y) - radius), max(0.0, abs(z) - radius))
    return math.hypot(depth, transverse), depth, transverse, math.hypot(y, z)


def describe(record, stream):
    points, radius = stream["tip"], stream["radius"]
    require(
        record["trace"] == stream["trace"]
        and record["scene"] == stream["scene"]
        and len(points) == record["steps"] + 1
        and radius > 0
        and math.isfinite(radius)
        and all(len(p) == 3 and all(math.isfinite(x) for x in p) for p in points),
        "replay geometry",
    )
    fields = ("gap_mm", "depth_mm", "transverse_mm", "axis_mm")
    if len(points) == 1:
        require(record["outcome"] != "success", "missing successful command")
        return {**record, "closest": None, **dict.fromkeys(fields), "reason": "no_action"}
    values = [coordinates(p, radius) for p in points[1:]]
    tick = min(range(len(values)), key=lambda i: values[i][0])
    gap, depth, transverse, _ = values[tick]
    if record["outcome"] == "success":
        require(gap < 0.000002, "successful tip")
        reason = "success"
    else:
        reason = "depth" if depth > transverse else "transverse" if depth < transverse else "tie"
    return {
        **record,
        "closest": tick + 1,
        **{k: round(x, 6) for k, x in zip(fields, values[tick], strict=True)},
        "reason": reason,
    }


def pair(a, b, first):
    """Two recorded commands with zero-based index t first affect state t + 1."""
    require(a["scene"] == b["scene"] and a["radius"] == b["radius"], "paired reset")
    n = min(len(a["tip"]), len(b["tip"]))
    stop = n if first is None else first + 1
    require(
        1 <= stop <= n and (first is None or stop < n) and a["tip"][:stop] == b["tip"][:stop],
        "paired positions",
    )
    tick = first + 5 if first is not None else None
    if tick is None or tick >= n:
        return None, None
    x, y = [coordinates(t["tip"][tick], t["radius"]) for t in (a, b)]
    return round(x[0] - y[0], 6), round(x[-1] - y[-1], 6)


def pairs(rows, positions):
    lookup = {(r["policy"], r["scene"]): r for r in rows if r["stage"] == "removal"}
    choices = {p["job"]: p for p in logs.read(probe.PLAN)["programs"]}
    for r in read(probe.HERE / "results" / "comparisons.csv"):
        plan = choices[r["job"]]
        scene = int(r["scene"])
        full, hidden = [lookup.get((plan[k], scene)) for k in ("full", probe.MASK)]
        if full is None or hidden is None:
            require("interrupted" in (r["full"], r["hidden"]), "unreported absent trace")
            continue
        first = int(r["first_change"]) if r["first_change"] else None
        a, b = full["gap_mm"], hidden["gap_mm"]
        delta = round(a - b, 6) if a is not None and b is not None else None
        gap, axis = pair(positions[full["trace"]], positions[hidden["trace"]], first)
        yield {
            **r,
            "full_closest_mm": a,
            "hidden_closest_mm": b,
            "delta_closest_mm": delta,
            "delta_gap_at_five_mm": gap,
            "delta_axis_at_five_mm": axis,
        }


def summarize(rows, comparisons):
    out = {}
    for arm in protocol.METHODS:
        group = [r for r in rows if r["arm"] == arm]
        misses = [
            r["gap_mm"] for r in group if r["gap_mm"] is not None and r["reason"] != "success"
        ]
        matched = [p for p in comparisons if p["arm"] == arm]
        values = {}
        for metric in ("delta_closest_mm", "delta_gap_at_five_mm", "delta_axis_at_five_mm"):
            data = [p[metric] for p in matched if p[metric] is not None]
            values[metric] = {
                "n": len(data),
                "closer": sum(x < 0 for x in data),
                "farther": sum(x > 0 for x in data),
                "median": median(data) if data else None,
            }
        out[arm] = {
            "replayed": len(group),
            "closest": dict(Counter(r["reason"] for r in group)),
            "misses": len(misses),
            "within_1_mm": sum(x <= 1 for x in misses),
            "within_5_mm": sum(x <= 5 for x in misses),
            "median_mm": median(misses) if misses else None,
            "masked_comparisons": values,
        }
    return out


def load(path):
    with lzma.open(path / "positions.json.xz", "rt") as f:
        return json.load(f)


def export(items, positions, out):
    require(set(positions) == {key for key, _, _ in items}, "trajectory coverage")
    records = [describe(row, positions[key]) for key, _, row in items]
    comparisons = list(pairs(records, positions))
    stats = {
        "trace_digest": logs.digest(positions),
        "episodes": len(records),
        "streams": len(positions),
        "actions": sum(len(r["tip"]) - 1 for r in positions.values()),
        "seconds_sum": sum(positions[k]["elapsed_s"] for k in sorted(positions)),
        "methods": summarize(records, comparisons),
    }
    out.mkdir(parents=True)
    diagnostics._csv(out / "episodes.csv", records)
    diagnostics._csv(out / "camera.csv", comparisons)
    diagnostics._json(out / "summary.json", stats)
    print(len(records), "recorded assignments,", len(comparisons), "camera pairs")


def video_series(clips, directory=HERE):
    """Align the reset and each recorded command to its actual post-command tip position."""
    recorded = load(directory)
    with (directory / "results" / "summary.json").open() as f:
        summary = json.load(f)
    require(logs.digest(recorded) == summary["trace_digest"], "published tip positions")
    result = {}
    for name, item in clips.items():
        record = recorded[item["trace"]]
        require(
            record["scene"] == item["scene"] and item["frames"] == len(record["tip"]),
            "video timing",
        )
        result[name] = [
            [round(x, 4) for x in coordinates(p, record["radius"])[:3]] for p in record["tip"]
        ]
    return result


def verify(directory=HERE):
    from report.release import same_directory

    with tempfile.TemporaryDirectory() as work:
        tables = Path(work) / "tables"
        export(list(streams()), load(directory), tables)
        same_directory(directory / "results", tables)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--replay", type=Path, help="New or resumed replay cache")
    parser.add_argument("--workers", type=int, default=8, choices=range(1, 9))
    args = parser.parse_args()
    if args.replay:
        protocol.verify(runtime=True)
        for live in (protocol.ROOT, probe.ROOT):
            if any(p.resolve().is_relative_to(live.resolve()) for p in (args.out, args.replay)):
                raise ValueError("Keep replay files separate from the source journals")
        if args.out.exists():
            raise FileExistsError("Use a new report directory")
        items = list(streams())
        positions = collect(items, args.replay, args.workers)
        args.out.mkdir(parents=True)
        with lzma.open(args.out / "positions.json.xz", "xt", preset=5) as f:
            json.dump(positions, f, separators=(",", ":"), sort_keys=True, allow_nan=False)
        export(items, positions, args.out / "results")
    verify(args.out)


if __name__ == "__main__":
    main()
