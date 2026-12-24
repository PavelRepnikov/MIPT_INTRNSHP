"""Audit tip estimates immediately before placement on the original B search recordings."""

import argparse
import math
import time
from collections import Counter
from contextlib import closing
from itertools import groupby
from pathlib import Path
from statistics import median

import numpy as np

from evaluator import recording, vision
from evaluator import simulator as sim
from search import evaluation, logs
from search.monitor import Monitor
from search.repair import rules
from search.repair.tracking import STAGES, Diagnosis
from search.resets import MatchedStarts
from study import design, register

from . import diagnostics
from .check_main import require, rows

SCALE = 3.0
PLACE = STAGES.index("place")
SEARCH = register.ROOT / "search" / sim.PEG


def catalogue(root=register.ROOT):
    """Match requests to parent recordings. Never choose by the success of the parent or edit."""
    cases = {}
    for job in design.jobs(design.main_plan()):
        if job.task != sim.PEG or job.condition != "phase":
            continue
        base = root / "search" / job.key
        decisions = [
            logs.read(logs.folder(base, i) / "decision.json") for i in range(1, job.slots + 1)
        ]
        anchors = {}
        for child in decisions:
            if child["operation"] != "mutate" or child["edit"]["allowed"] != "place":
                continue
            slot = child["edit"]["anchor"]
            parent = decisions[slot - 1]
            require(
                0 < slot < child["slot"]
                and parent["status"] == "evaluated"
                and child["parent"] == slot
                and child["edit"]["evidence"] == rules.review(parent["trials"])
                and child["edit"]["evidence"]["phase"] == "place",
                "placement mutation",
            )
            anchors.setdefault(slot, []).append(child["slot"])
        for slot, edits in anchors.items():
            parent = decisions[slot - 1]
            for seed, trial in zip(job.scenes, parent["trials"], strict=True):
                path = logs.folder(base, slot) / f"{seed}.json"
                record = logs.read(path)
                key = logs.digest(record)
                require(
                    record["policy"] == parent["policy"]
                    and seed == trial["seed"]
                    and record["episode"]["task"] == sim.PEG
                    and evaluation.summarize(record) == trial
                    and key not in cases,
                    "recorded parent",
                )
                cases[key] = (job.key, slot, edits, path)
    require(
        len(cases) == 384
        and len({job for job, *_ in cases.values()}) == 20
        and len({(job, slot) for job, slot, *_ in cases.values()}) == 48
        and len({(job, x) for job, _, edits, _ in cases.values() for x in edits}) == 110,
        "placement cohort",
    )
    return cases


def vector_mm(array):
    return [round(1000 * float(x), 6) for x in array]


def tip(pose, length, goal):
    point = pose[:3, 3] + length * pose[:3, 0]
    offset = goal[:3, 1:3].T @ (point - goal[:3, 3])
    return {"world": vector_mm(point), "offset": vector_mm(offset)}


def measure(obs, observer):
    """Only public information through the last pre-placement frame is available here."""
    track = observer.track
    scene = track.scene
    if scene is None or not scene.goals:
        return {"reason": "missing_opening"}
    if track.grip is None or track.finished or track.lost:
        return {"reason": "no_grip"}
    if not track.lifted or track.accepted < 2 or track.travel < 0.045:
        return {"reason": "unverified_transport"}
    if abs(float(sum(obs.qpos[-2:])) - track.width) > 0.007:
        return {"reason": "width_changed"}
    expected = observer.profile.fk(obs.qpos) @ np.linalg.inv(track.grip)
    half = scene.parts[0].half
    estimate = vision.track_peg(obs, expected, half)
    if estimate is None:
        return {"reason": "occluded"}
    return {
        "reason": "measured",
        "rigid": tip(expected, half[0], scene.goals[0]),
        "wrist": tip(estimate, half[0], scene.goals[0]),
    }


class Replay(MatchedStarts):
    """A phase recorded with command k refers to the image immediately before command k."""

    def inspect(self, obs, info):
        self.monitor(obs)
        self.observer(obs)
        t = self.observer.tick
        if self.sample is not None or t >= len(self.driver) or self.driver[t] != PLACE:
            return
        self.sample = {"entry": t, **measure(obs, self.observer)}
        if self.sample["reason"] == "measured":
            # Never pass the evaluator reference back to the public measurement.
            base = self.unwrapped
            point = base.peg_head_pose
            local = sim.array((base.box_hole_pose.inv() * point).p)[0]
            actual = sim.array(info["peg_head_pos_at_hole"])[0]
            require(np.allclose(actual, local, rtol=0, atol=1e-6), "native tip frame")
            self.sample["reference"] = {
                "world": vector_mm(sim.array(point.p)[0]),
                "offset": vector_mm(actual[1:]),
            }

    def reset(self, **args):
        obs, info = super().reset(**args)
        self.observer = Diagnosis(sim.PEG, camera=True, entry=True)
        self.monitor = Monitor(sim.PEG)
        self.sample = None
        self.inspect(obs, info)
        return obs, info

    def step(self, action):
        self.observer.phases.append(self.driver[self.observer.tick])
        result = self.env.step(action)
        self.inspect(sim.observe(result[0], False), result[-1])
        return result

    def run(self, path, original):
        episode, meta = recording.read(path, expected_policy=original["policy"])
        self.driver = original["driver"]
        require(len(self.driver) == len(episode.actions), "command phases")
        start = time.perf_counter()
        recording.replay(self, episode, meta)
        monitor = self.monitor.report()
        diag, _ = self.observer.finish(episode.outcome, monitor)
        require(monitor == original["monitor"] and diag == original["diagnosis"], "diagnosis")
        sample = self.sample or {"entry": None, "reason": "no_command"}
        return {**sample, "elapsed_s": time.perf_counter() - start}


def describe(original, sample):
    driver = original["driver"]
    t = driver.index(PLACE) if PLACE in driver else None
    diag = original["diagnosis"]
    prior = diag.get("clearance", {}).get("result")
    require(
        t == sample["entry"]
        and t == diag.get("entry_tick", t)
        and (t is None) == (sample["reason"] == "no_command")
        and sample["reason"]
        in (
            "no_command",
            "no_grip",
            "unverified_transport",
            "width_changed",
            "missing_opening",
            "occluded",
            "measured",
        )
        and math.isfinite(sample["elapsed_s"])
        and sample["elapsed_s"] > 0,
        "placement frame",
    )
    category = (
        "stable" if diag.get("stable") else "outside" if prior == "outside_approach" else "other"
    )
    row = {
        "policy": original["policy"],
        "scene": original["episode"]["seed"],
        "entry": t,
        "prior": category,
        "reason": sample["reason"],
        "delta_y_mm": None,
        "delta_z_mm": None,
        "size_mm": None,
        "rigid_mm": None,
        "wrist_mm": None,
        "rigid_world_mm": None,
        "wrist_world_mm": None,
    }
    names = {"rigid", "wrist", "reference"} if sample["reason"] == "measured" else set()
    require(set(sample) == names | {"entry", "reason", "elapsed_s"}, "tip data")
    if names:
        for name in names:
            for plane, dims in (("world", 3), ("offset", 2)):
                v = sample[name][plane]
                require(len(v) == dims and all(math.isfinite(x) for x in v), "tip vector")
        a, b = sample["rigid"]["offset"], sample["wrist"]["offset"]
        row.update(delta_y_mm=b[0] - a[0], delta_z_mm=b[1] - a[1], size_mm=math.dist(a, b))
        for key in ("rigid", "wrist"):
            for plane, suffix in (("world", "_world_mm"), ("offset", "_mm")):
                row[key + suffix] = math.dist(sample[key][plane], sample["reference"][plane])
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}


def summarize(items):
    paired = [r for r in items if r["reason"] == "measured"]
    stats = {
        "layouts": len(items),
        "reasons": dict(Counter(r["reason"] for r in items)),
        "pairs": len(paired),
        "large": sum(r["size_mm"] >= SCALE for r in paired),
    }
    for kind, suffix in (("offset", "_mm"), ("world", "_world_mm")):
        a = [r["rigid" + suffix] for r in paired]
        b = [r["wrist" + suffix] for r in paired]
        stats[kind] = {
            "median_rigid_mm": median(a) if a else None,
            "median_wrist_mm": median(b) if b else None,
            "median_decrease_mm": median([x - y for x, y in zip(a, b, strict=True)]) if a else None,
            "rigid_within": sum(x <= SCALE for x in a),
            "wrist_within": sum(y <= SCALE for y in b),
            "improved": sum(y < x for x, y in zip(a, b, strict=True)),
            "worsened": sum(y > x for x, y in zip(a, b, strict=True)),
        }
    return stats


def reach(parents, minimum):
    active = [p for p in parents if p[minimum] >= 2]
    return {
        "parents": len(active),
        "requests": sum(p["uses"] for p in active),
        "searches": len({p["job"] for p in active}),
    }


def collect(cases, cache):
    cache.mkdir(parents=True, exist_ok=True)
    data = {}
    runner = logs.digest(Path(__file__).read_text())
    with logs.locked(cache), closing(sim.make_env(sim.PEG, False)) as base:
        replay = Replay(base, SEARCH, replay=True)
        for i, (key, (_, _, _, path)) in enumerate(cases.items(), 1):
            file = cache / f"{key}.json"
            if not file.exists():
                logs.write(
                    file,
                    {"key": key, "runner": runner, "sample": replay.run(path, logs.read(path))},
                )
            item = logs.read(file)
            require(item["key"] == key and item["runner"] == runner, "cached measurement")
            data[key] = item["sample"]
            if i % 8 == 0:
                print(f"Placement signal {i}/{len(cases)}", flush=True)
    return data


def export(cases, data, folder, *, verify):
    require(set(data) == set(cases), "parent coverage")
    layouts = [
        {
            "job": job,
            "anchor": slot,
            "uses": len(edits),
            "slots": " ".join(map(str, edits)),
            "record": key,
            **describe(logs.read(path), data[key]),
        }
        for key, (job, slot, edits, path) in cases.items()
    ]
    parents = []
    for _, group in groupby(layouts, key=lambda x: x["policy"]):
        records = list(group)
        require(len(records) == 8, "eight parent layouts")
        info = summarize(records)
        parents.append(
            {
                **{k: records[0][k] for k in ("job", "anchor", "uses", "slots", "policy")},
                "pairs": info["pairs"],
                "large": info["large"],
                **info["offset"],
            }
        )
    require(len({p["policy"] for p in parents}) == 48, "distinct parent coverage")
    summary = {
        "cases": logs.digest(data),
        "seconds": sum(data[k]["elapsed_s"] for k in cases),
        "reach": {k: reach(parents, k) for k in ("pairs", "large")},
        "all": summarize(layouts),
        **{
            k: summarize([r for r in layouts if r["prior"] == k])
            for k in ("stable", "outside", "other")
        },
        "large": summarize([r for r in layouts if (r["size_mm"] or 0) >= SCALE]),
    }
    index = folder / "summary.json"
    if verify:
        require(logs.read(index) == summary, "placement signal totals")
    else:
        folder.mkdir(parents=True)
        logs.write(folder / "samples.json", data)
        logs.write(index, summary)
    for name, entries in (("layouts", layouts), ("parents", parents)):
        path = folder / f"{name}.csv"
        if verify:
            require(
                rows(path)
                == [{k: "" if v is None else str(v) for k, v in e.items()} for e in entries],
                name,
            )
        else:
            diagnostics._csv(path, entries)
    print(summary["reach"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if any(
        p and p.resolve().is_relative_to(register.ROOT.resolve()) for p in (args.folder, args.cache)
    ):
        parser.error("Keep diagnostics outside the scored journals")
    register.verify(history=True)
    cases = catalogue()
    data = logs.read(args.folder / "samples.json") if args.verify else collect(cases, args.cache)
    export(cases, data, args.folder, verify=args.verify)


if __name__ == "__main__":
    main()
