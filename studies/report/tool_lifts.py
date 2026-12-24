"""Audit ToolHang retention, held tip prediction and stand visibility by replaying actions."""

import argparse
import json
import lzma
import math
import time
from contextlib import closing
from itertools import groupby
from pathlib import Path
from statistics import median

import numpy as np

from evaluator import recording
from evaluator import simulator as sim
from evaluator.vision import tools
from search import logs
from search.repair.tracking import Diagnosis
from search.resets import MatchedStarts
from study import design, register

from . import diagnostics, peg_edits
from .check_main import require, rows

PROBES = range(0, 101, 10)
FIELDS = (
    "lift",
    "approached",
    "steady",
    "grip",
    "confirmed",
    "has_rim",
    "gap_mm",
    "tip_error_mm",
    "rim_error_mm",
)


def catalogue():
    """Only search records are eligible. A repeated episode contributes one reference per slot."""
    root = register.ROOT / "search"
    cases = {}
    for job in design.jobs(register.verify(history=True)["plan"]):
        if job.task != sim.TOOLHANG:
            continue
        for slot in range(1, job.slots + 1):
            folder = logs.folder(root / job.key, slot)
            decision = logs.read(folder / "decision.json")
            for trial in decision["trials"]:
                key = trial["seed"]
                path = folder / f"{key}.json"
                saved = logs.read(path)
                ep = saved["episode"]
                require(
                    key in job.scenes
                    and ep["seed"] == key
                    and ep["task"] == job.task
                    and saved["policy"] == decision["policy"]
                    and saved["diagnosis"] == trial["feedback"]["diagnosis"],
                    "ToolHang recording",
                )
                if "frame_lifted" not in ep["milestones"]:
                    continue
                stream = logs.digest(
                    [peg_edits.stream_key(saved), saved["driver"], saved["diagnosis"]]
                )
                cases.setdefault(stream, []).append(path)
    require(len(cases) == 57 and sum(map(len, cases.values())) == 177, "lift coverage")
    return cases


def rim_center(native):
    """Table coordinates of the center of the four physical wall tops, not the base center."""
    data = native.sim.data
    walls = [native.obj_geom_id[f"stand_wall_{i}"] for i in range(4)]
    up = np.asarray(data.geom_xmat)[walls].reshape(4, 3, 3)[:, :, 2]
    dz = np.asarray(native.sim.model.geom_size)[walls, 2:3]
    center = (np.asarray(data.geom_xpos)[walls] + up * dz).mean(axis=0)
    body = native.obj_body_id["stand"]
    offset = np.r_[native.stand.mount_location, native.stand.size[2] / 2]
    cross_check = data.body_xpos[body] + data.body_xmat[body].reshape(3, 3) @ offset
    require(np.max(np.abs(center - cross_check)) < 1e-8, "stand opening in table coordinates")
    return center - native.table_offset


def mm(a, b):
    return float(1000 * np.linalg.norm(a - b))


class Replay(MatchedStarts):
    """The observer sees only the unaltered public stream. Native quantities score it separately."""

    def reset(self, **args):
        obs, info = super().reset(**args)
        self.observer = Diagnosis(sim.TOOLHANG)
        self.samples = []
        self.measure(obs, False)
        return obs, info

    def step(self, action):
        result = self.env.step(action)
        self.measure(result[0], bool(self.env.milestones()["frame_lifted"]))
        return result

    def measure(self, obs, lift):
        observer = self.observer
        observer(obs)
        tick, seen = observer.tick, observer.track
        require(seen.scene is None or seen.scene.name == "frame", "unexpected stage transition")
        estimate = tools.socket(obs) if tick in PROBES else None
        checking = seen.last_tick == tick
        predicted = None
        if checking:
            pose = observer.profile.fk(obs.qpos) @ np.linalg.inv(seen.grip)
            predicted = pose[:3, 3] + pose[:3, 0] * tools.TIP
        native = self.env.native
        rim = rim_center(native)
        tip = native.sim.data.site_xpos[native.obj_site_id["frame_tip_site"]] - native.table_offset
        self.samples.append(
            [
                lift,
                bool(seen.approached),
                int(seen.steady),
                seen.grip is not None,
                bool(seen.lifted),
                seen.scene is not None and seen.scene.staging is not None,
                mm(tip, rim) if lift else None,
                mm(tip, predicted) if checking else None,
                mm(estimate, rim) if estimate is not None else None,
            ]
        )

    def run(self, path):
        original = logs.read(path)
        episode, meta = recording.read(path, expected_policy=original["policy"])
        start = time.perf_counter()
        recording.replay(self, episode, meta)
        self.observer.phases = original["driver"]
        diagnosis, _ = self.observer.finish(episode.outcome, original["monitor"])
        require(diagnosis == original["diagnosis"], "reconstructed public diagnosis")
        return {
            "elapsed_s": time.perf_counter() - start,
            "diagnosis": diagnosis,
            "samples": self.samples,
        }


def describe(saved, value):
    ep = saved["episode"]
    require(value["diagnosis"] == saved["diagnosis"], "ToolHang observer")
    require(math.isfinite(value["elapsed_s"]) and value["elapsed_s"] > 0, "replay time")
    ticks = [dict(zip(FIELDS, row, strict=True)) for row in value["samples"]]
    require(len(ticks) == len(ep["actions"]) + 1 and len(ticks) > max(PROBES), "tick coverage")
    for t, sample in enumerate(ticks):
        require(
            all(type(sample[k]) is bool for k in FIELDS[:6] if k != "steady"), "observation flags"
        )
        require(type(sample["steady"]) is int and 0 <= sample["steady"] <= 6, "steady tick count")
        for field in FIELDS[6:]:
            x = sample[field]
            require(
                x is None or (type(x) is float and math.isfinite(x) and x >= 0), "replay distance"
            )
        require(
            sample["lift"] == (sample["gap_mm"] is not None)
            and (sample["tip_error_mm"] is None or sample["grip"])
            and (sample["rim_error_mm"] is None or t in PROBES),
            "measurement timing",
        )
    lifted = [s for s in ticks if s["lift"]]
    onset = next((t for t, s in enumerate(ticks) if s["lift"]), None)
    require(onset == ep["milestones"]["frame_lifted"], "first native lift")
    longest = max(len(list(g)) for on, g in groupby(ticks, lambda s: s["lift"]) if on)
    checks = [s["tip_error_mm"] for s in lifted if s["tip_error_mm"] is not None]
    probes = {t: ticks[t]["rim_error_mm"] for t in PROBES if ticks[t]["rim_error_mm"] is not None}
    first = next(iter(probes), None)
    return {
        "scene": ep["seed"],
        "reason": saved["diagnosis"]["reason"],
        "first_lift": onset,
        "lift_ticks": len(lifted),
        "longest_lift": longest,
        "minimum_gap_mm": min(s["gap_mm"] for s in lifted),
        "approach": any(s["approached"] for s in ticks),
        "max_steady": max(s["steady"] for s in ticks),
        "grip": any(s["grip"] for s in ticks),
        "grip_during_lift": any(s["grip"] for s in lifted),
        "checked": any(s["tip_error_mm"] is not None for s in ticks),
        "lift_checks": len(checks),
        "median_tip_error_mm": median(checks) if checks else None,
        "confirmed": any(s["confirmed"] for s in ticks),
        "stored_rim": ticks[10]["has_rim"],
        "reset_error_mm": probes.get(0),
        "ten_error_mm": probes.get(10),
        "first_probe": first,
        "first_error_mm": probes.get(first),
    }


def tally(cases):
    tip = [r["median_tip_error_mm"] for r in cases if r["lift_checks"]]
    return {
        "count": len(cases),
        "duration_six": sum(r["longest_lift"] >= 6 for r in cases),
        "duration_twenty": sum(r["longest_lift"] >= 20 for r in cases),
        "median_ticks": median(r["longest_lift"] for r in cases),
        "within_70mm": sum(r["minimum_gap_mm"] < 70 for r in cases),
        "min_gap_mm": min(r["minimum_gap_mm"] for r in cases),
        "median_gap_mm": median(r["minimum_gap_mm"] for r in cases),
        **{
            k: sum(r[k] for r in cases)
            for k in ("approach", "grip", "grip_during_lift", "checked", "confirmed", "stored_rim")
        },
        "checked_during_lift": len(tip),
        "checks_during_lift": sum(r["lift_checks"] for r in cases),
        "median_tip_error_mm": median(tip) if tip else None,
        "reset_fit": sum(r["reset_error_mm"] is not None for r in cases),
        "ten_fit": sum(r["ten_error_mm"] is not None for r in cases),
        "first_fit": sum(r["first_probe"] is not None for r in cases),
        "accurate_first": sum(
            r["first_error_mm"] is not None and r["first_error_mm"] <= 5 for r in cases
        ),
    }


def collect(cases, cache):
    cache.mkdir(parents=True, exist_ok=True)
    with closing(sim.make_env(sim.TOOLHANG, False)) as base:
        replay = Replay(base, register.ROOT / "search" / sim.TOOLHANG, replay=True)
        for i, (stream, paths) in enumerate(cases.items(), 1):
            file = cache / f"{stream}.json"
            if not file.exists():
                result = replay.run(paths[0])
                describe(logs.read(paths[0]), result)
                logs.write(file, {"stream": stream, **result})
            saved = logs.read(file)
            require(saved["stream"] == stream, "cached ToolHang trace")
            print(f"ToolHang replay {i}/{len(cases)}", flush=True)
    return {k: logs.read(cache / f"{k}.json") for k in cases}


def export(cases, data, directory, *, verify):
    require(set(data) == set(cases), "ToolHang stream coverage")
    streams, assignments = [], []
    for key, paths in cases.items():
        result = data[key]
        require(result["stream"] == key, "lift stream identity")
        one = describe(logs.read(paths[0]), result)
        streams.append({"stream": key, "records": len(paths), **one})
        for path in paths:
            record = logs.read(path)
            assignments.append(
                {
                    "stream": key,
                    "file": str(path.relative_to(register.ROOT)),
                    "policy": record["policy"],
                    **one,
                }
            )
    summary = {
        "fields": list(FIELDS),
        "seconds": sum(data[k]["elapsed_s"] for k in cases),
        "streams": tally(streams),
        "records": tally(assignments),
    }
    summary["records"]["sources"] = len({r["policy"] for r in assignments})
    index = directory / "summary.json"
    if verify:
        require(json.loads(index.read_text()) == summary, "ToolHang replay totals")
    else:
        directory.mkdir(parents=True)
        diagnostics._json(index, summary)
        with lzma.open(directory / "samples.json.xz", "xt") as f:
            json.dump(data, f, allow_nan=False, separators=(",", ":"))
    for name, entries in (("streams", streams), ("assignments", assignments)):
        file = directory / f"{name}.csv"
        if verify:
            require(
                rows(file)
                == [{k: "" if v is None else str(v) for k, v in e.items()} for e in entries],
                name,
            )
        else:
            diagnostics._csv(file, entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify == bool(args.cache):
        parser.error("Choose --verify or supply --cache for simulator replay")
    cases = catalogue()
    if args.verify:
        with lzma.open(args.directory / "samples.json.xz", "rt") as file:
            data = json.load(file)
    else:
        if args.directory.exists():
            raise FileExistsError(args.directory)
        data = collect(cases, args.cache)
    export(cases, data, args.directory, verify=args.verify)
    print(f"Checked {len(data)} distinct lifted ToolHang streams.")


if __name__ == "__main__":
    main()
