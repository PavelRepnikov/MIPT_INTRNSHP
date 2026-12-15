"""Audit observed motion cues by replaying actions, without executing any controller."""

import json
import lzma
import math
import multiprocessing as mp
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import batched

from evaluator import recording
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design, register

from . import cue_plan, diagnostics, frame_cues, peg_edits
from .check_main import require, rows

WIDTH = 8
_env = None


def search_cases():
    groups = {}
    root = register.ROOT / "search"
    for job in design.jobs(design.main_plan()):
        if job.task != sim.TOOLHANG:
            continue
        for slot in range(1, job.slots + 1):
            folder = logs.folder(root / job.key, slot)
            decision = logs.read(folder / "decision.json")
            for trial in decision["trials"]:
                seed = trial["seed"]
                path = folder / f"{seed}.json"
                saved = logs.read(path)
                require(
                    seed in job.scenes
                    and saved["episode"]["task"] == job.task
                    and saved["policy"] == decision["policy"]
                    and evaluation.summarize(saved) == trial,
                    "search evidence",
                )
                key = logs.digest(
                    [peg_edits.stream_key(saved), saved["driver"], saved["diagnosis"]]
                )
                groups.setdefault(key, []).append((job.key, slot, path))
    require(len(groups) == 646 and sum(map(len, groups.values())) == 1736, "search streams")
    return groups


def panel_cases(trials):
    groups = {}
    for trial in trials:
        if trial["outcome"] == "interrupted":
            continue
        job, slot = trial["job"], trial["slot"]
        path = cue_plan.ROOT / "development" / job / str(slot) / f"{trial['scene']}.json"
        saved = logs.read(path)
        ep = saved["episode"]
        require(
            saved["policy"] == trial["policy"]
            and ep["task"] == sim.TOOLHANG
            and ep["seed"] == trial["scene"]
            and ep["milestones"] == trial["events"]
            and ep["outcome"] == trial["outcome"],
            "panel evidence",
        )
        key = logs.digest([saved["policy"], peg_edits.stream_key(saved)])
        require(key not in groups, "duplicate development assignment")
        groups[key] = [(job, slot, path)]
    return groups


class Replay(MatchedStarts):
    """Public signals receive observations only. The evaluator labels their timing separately."""

    def reset(self, **args):
        obs, info = super().reset(**args)
        self.signals = frame_cues.Signals()
        self.signals(obs)
        self.positive = []
        return obs, info

    def step(self, action):
        result = self.env.step(action)
        self.signals(result[0])
        if self.env.milestones()["frame_lifted"]:
            self.positive.append(self.signals.observer.tick)
        return result

    def run(self, path):
        original = logs.read(path)
        episode, meta = recording.read(path, expected_policy=original["policy"])
        start = time.perf_counter()
        recording.replay(self, episode, meta)
        result = self.signals.report(episode.outcome, original.get("driver"))
        return {**result, "positive": self.positive, "seconds": time.perf_counter() - start}


def describe(saved, value):
    ep = saved["episode"]
    n = len(ep["actions"])
    require(value["monitor"] == saved["monitor"], "original progress monitor")
    require(value["diagnosis"] == saved.get("diagnosis"), "original diagnosis")
    require(math.isfinite(value["seconds"]) and value["seconds"] > 0, "replay time")
    ticks = value["positive"]
    require(
        ticks == sorted(set(ticks)) and all(type(t) is int and 0 < t <= n for t in ticks),
        "native tick sequence",
    )
    require(
        next(iter(ticks), None) == ep["milestones"].get("frame_lifted"), "first native frame lift"
    )
    last, grip = -5, 1
    for tick, serial, visible in value["checks"]:
        require(
            type(tick) is int
            and 0 < tick <= n
            and tick >= last + 5
            and type(serial) is int
            and grip <= serial
            and type(visible) is bool,
            "public check trace",
        )
        last, grip = tick, serial
    events = frame_cues.events(value["monitor"], value["strict"], value["checks"])
    require(
        all(t is None or type(t) is int and 0 < t <= n for t in events.values()),
        "signal timestamps",
    )
    require(
        events["strict"] is None or events["strict"] in {c[0] for c in value["checks"]},
        "strict check",
    )
    return {
        "policy": saved["policy"],
        "scene": ep["seed"],
        "outcome": ep["outcome"],
        "valid": ep["outcome"] not in evaluation.ERRORS,
        "frame": bool(ticks),
        "wrench": "tool_lifted" in ep["milestones"],
        "assembled": "assembled" in ep["milestones"],
        "first_frame": next(iter(ticks), None),
        **events,
        **{f"{name}_during": t in ticks for name, t in events.items()},
    }


def execute(base, key, path, output):
    global _env
    if _env is None:
        _env = Replay(sim.make_env(sim.TOOLHANG, False), base, replay=True)
    require(_env.path == base / "starts" and not output.exists(), "replay target")
    value = _env.run(path)
    describe(logs.read(path), value)
    logs.write(output, {"key": key, **value})


def collect(groups, base, cache):
    cache.mkdir(parents=True, exist_ok=True)
    identity = {"plan": logs.digest(logs.read(cue_plan.PLAN)), "streams": logs.digest(list(groups))}
    with logs.locked(cache):
        manifest = cache / "manifest.json"
        if not manifest.exists():
            require(not any(cache.glob("*.json")), "missing cache manifest")
            logs.write(manifest, identity)
        require(logs.read(manifest) == identity, "cache identity")
        todo = [
            (key, group[0][2], cache / f"{key}.json")
            for key, group in groups.items()
            if not (cache / f"{key}.json").exists()
        ]
        done = len(groups) - len(todo)
        timing = cache / "timing.json"
        if todo or not timing.exists() or logs.read(timing)["running"]:
            with (
                records.ActiveTimer(cache) as timer,
                ProcessPoolExecutor(
                    max_workers=WIDTH, mp_context=mp.get_context("spawn")
                ) as workers,
            ):
                for batch in batched(todo, 4 * WIDTH):
                    futures = [workers.submit(execute, base, *args) for args in batch]
                    for future in futures:
                        future.result()
                    timer.checkpoint()
                    done += len(batch)
                    print(f"ToolHang cue replay {done}/{len(groups)}", flush=True)
        return {
            "identity": identity,
            "timer": logs.read(timing),
            "samples": {k: logs.read(cache / f"{k}.json") for k in groups},
        }


def confusion(items, name):
    hits = [r for r in items if r[name] is not None]
    tp = sum(r["frame"] for r in hits)
    fp = len(hits) - tp
    fn = sum(r["frame"] for r in items) - tp
    return {
        "n": len(items),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": len(items) - tp - fp - fn,
        "during_lift": sum(r[f"{name}_during"] for r in hits),
        "false_with_wrench": sum(r["wrench"] and not r["frame"] for r in hits),
    }


def table(path, items, *, verify):
    if verify:
        require(
            rows(path) == [{k: "" if v is None else str(v) for k, v in e.items()} for e in items],
            path.name,
        )
    else:
        diagnostics._csv(path, items)


def information(path, data, *, verify):
    if verify:
        require(json.loads(path.read_text()) == data, path.name)
    else:
        diagnostics._json(path, data)


def audit(groups, root, cache, output):
    verify = cache is None
    samples = output / "samples.json.xz"
    if verify:
        with lzma.open(samples, "rt") as file:
            data = json.load(file)
    else:
        if output.exists():
            raise FileExistsError(output)
        data = collect(groups, root / sim.TOOLHANG, cache)
        output.mkdir(parents=True)
        with lzma.open(samples, "xt") as file:
            json.dump(data, file, allow_nan=False, separators=(",", ":"))
    require(
        data["identity"]
        == {
            "plan": logs.digest(logs.read(cue_plan.PLAN)),
            "streams": logs.digest(list(groups)),
        }
        and list(groups) == list(data["samples"])
        and not data["timer"]["running"],
        "replay coverage",
    )
    streams, assignments = [], []
    for key, group in groups.items():
        value = data["samples"][key]
        require(key == value["key"], "stream key")
        for i, (job, slot, path) in enumerate(group):
            row = {
                "stream": key,
                "job": job,
                "slot": slot,
                **describe(logs.read(path), value),
            }
            if not i:
                streams.append(row)
            assignments.append(row)
    accuracy = []
    for group, items in (("streams", streams), ("records", assignments)):
        for subset, valid in (("all", items), ("valid", [r for r in items if r["valid"]])):
            for cue in frame_cues.NAMES:
                accuracy.append(
                    {"group": group, "subset": subset, "cue": cue, **confusion(valid, cue)}
                )
    table(output / "episodes.csv", assignments, verify=verify)
    table(output / "accuracy.csv", accuracy, verify=verify)
    info = {
        "records": len(assignments),
        "distinct": len(streams),
        "worker_seconds": sum(x["seconds"] for x in data["samples"].values()),
        "timer": data["timer"],
    }
    information(output / "replay.json", info, verify=verify)
    return assignments
