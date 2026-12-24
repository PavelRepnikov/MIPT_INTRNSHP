"""Replay the chosen movement to measure contacts. This module never chooses actions."""

import argparse
import base64
import json
import lzma
import math
import tempfile
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from statistics import median

import imageio_ffmpeg
import numpy as np

from evaluator import recording, rollout
from evaluator import simulator as sim
from report.approach import gap_mm
from report.diagnostics import _csv
from search import logs
from search.resets import MatchedStarts

from . import checkpoint, run
from . import design as d

OUT = d.HERE / "contacts"
PAIR = (14, 15)


class Forces(MatchedStarts):
    """Read the simulator once at each command boundary, outside the robot program."""

    def reset(self, **kw):
        self.samples = []
        return super().reset(**kw)

    def step(self, action):
        result = self.env.step(action)
        env = self.unwrapped
        camera = env.agent.robot.links_map["camera_link"]
        self.samples.append(
            [
                float(
                    np.linalg.norm(sim.array(env.scene.get_pairwise_contact_forces(obj, env.box)))
                )
                for obj in (camera, env.peg)
            ]
        )
        return result


def shared_case(cases, scenes):
    paired = {(c["parent"], c["scene"]): c["win"] for c in cases}
    for s in scenes:
        if all((p, s) in paired for p in PAIR) and paired[14, s] != paired[15, s]:
            return s
    raise ValueError("The chosen programs have no discordant shared alert")


def schedule(root, history):
    search, branches = run.verify_stage(root, "search", history=history)
    assessment, tests = run.verify_stage(root, "assessment", history=history)
    chosen = search["data"]["selected"]
    seen = {r["parent"] for r in branches}
    cases = []
    for stage, records in (("search", branches), ("assessment", tests)):
        for r in records:
            if r["move"] == chosen:
                g = "seen" if r["parent"] in seen else "new"
                cases.append({**r, "group": "development" if stage == "search" else g})
    scene = shared_case(cases, logs.read(d.LOCK)["plan"]["assessment"])
    d.require(chosen == 22 and scene == 2124171405 and len(cases) == 555, "contact replay scope")
    binding = {
        "selection": logs.digest(search),
        "assessment": logs.digest(assessment),
        "scene": scene,
        "move": chosen,
        "inputs": {
            name: sha256((d.HERE / name).read_bytes()).hexdigest()
            for name in ("contacts.py", "CONTACTS.md", "checkpoint.py")
        },
    }
    return binding, cases


def inputs(root, case):
    p, s = case["parent"], case["scene"]
    dev = case["group"] == "development"
    stage = "screen" if dev else "assessment"
    method = "search" if dev else "assessment"
    base = logs.read(run.raw(root, stage, p, s, -2))["result"]
    selected = logs.read(run.raw(root, method, p, s, case["move"]))["result"]
    return stage, base, selected


def sustained(samples, threshold):
    return len(samples) >= 5 and all(x > threshold for x in samples[-5:])


def measurements(case, frame, samples):
    t = case["trigger"]
    d.require(
        len(samples) == case["steps"]
        and all(
            len(pair) == 2 and all(math.isfinite(x) and x >= 0 for x in pair) for pair in samples
        ),
        "contact samples",
    )
    camera, peg = zip(*samples[t:], strict=True)
    hand, _, tip = frame
    return {
        **{k: case[k] for k in ("group", "parent", "scene", "trigger", "steps", "win")},
        "projection_mm": tip[0] - hand,
        "camera_at_warning_n": samples[t - 1][0],
        "camera_peak_n": max(camera),
        "camera_last_n": camera[-1],
        "camera_first_above_1n": next((t + i for i, x in enumerate(camera, 1) if x > 1), None),
        **{f"camera_final_5_above_{x}n": int(sustained(camera, x)) for x in (0, 1, 10)},
        "peg_peak_n": max(peg),
        "peg_last_n": peg[-1],
        "peg_final_5_above_1n": int(sustained(peg, 1)),
    }


def counts(rows):
    results = {}
    for group in ("development", "seen", "new"):
        panel = [r for r in rows if r["group"] == group]
        results[group] = {}
        for outcome, label in ((0, "miss"), (1, "win")):
            records = [r for r in panel if r["win"] == outcome]
            final = sum(r["camera_final_5_above_1n"] for r in records)
            results[group][label] = {
                "trials": len(records),
                "camera_any": sum(r["camera_peak_n"] > 1 for r in records),
                "camera_final": final,
                "camera_final_above_0n": sum(r["camera_final_5_above_0n"] for r in records),
                "camera_final_above_10n": sum(r["camera_final_5_above_10n"] for r in records),
                "camera_and_peg_final": sum(
                    r["camera_final_5_above_1n"] and r["peg_final_5_above_1n"] for r in records
                ),
                "peg_final": sum(r["peg_final_5_above_1n"] for r in records),
                "median_projection_mm": median(r["projection_mm"] for r in records)
                if records
                else None,
            }
    return results


def describe(root, folder, binding, cases, trials):
    rows, videos = [], []
    for c, packet in zip(cases, trials, strict=True):
        p, s, t = c["parent"], c["scene"], c["trigger"]
        _, base, chosen = inputs(root, c)
        d.require(
            packet["episode"] == logs.digest(chosen["episode"]) and base["end"] == t,
            "original trigger and movement",
        )
        values = packet["samples"]
        row = measurements(c, base["public"]["frames"][t], values)
        rows.append(row)
        if p in PAIR and s == binding["scene"]:
            path = folder / f"p{p}.mp4"
            frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
            hz = base["simulator"]["control_hz"]
            d.require(frames == c["steps"] + 1 and abs(frames / hz - seconds) < 0.02, "clip length")
            videos.append(
                {
                    **row,
                    "file": path.name,
                    "fps": hz,
                    "sha256": sha256(path.read_bytes()).hexdigest(),
                    "episode": packet["episode"],
                    "gap_mm": [round(gap_mm(x, chosen["radius"]), 4) for x in chosen["tip"]],
                    "forces_n": values,
                }
            )
    d.require(tuple(v["parent"] for v in videos) == PAIR, "illustrative pair")
    return rows, {
        "trials": len(rows),
        "commands": sum(r["steps"] for r in rows),
        "rounded_resets": sum(r["rounded_channels"] > 0 for r in trials),
        "by_group": counts(rows),
        "videos": videos,
    }


def collect(root, dest):
    d.require(not dest.exists() and not dest.is_symlink(), "new contact directory")
    d.verify(runtime=True)
    binding, cases = schedule(root, history=True)

    def produce(missing):
        with closing(sim.make_env(sim.PEG, False)) as raw, tempfile.TemporaryDirectory() as tmp:
            for case in missing:
                stage, base, chosen = inputs(root, case)
                env = Forces(raw, root / stage, replay=True)
                name = None
                if case["parent"] in PAIR and case["scene"] == binding["scene"]:
                    name = Path(tmp) / f"p{case['parent']}.mp4"
                rec = rollout.Episode(**chosen["episode"])
                recording.replay(env, rec, base["simulator"], name)
                yield {
                    "episode": logs.digest(chosen["episode"]),
                    "rounded_channels": env.capture["rounded_channels"],
                    "samples": env.samples,
                    "video": base64.b64encode(name.read_bytes()).decode() if name else None,
                }

    trials, elapsed, partial = checkpoint.measure(
        checkpoint.directory(dest, OUT), binding, cases, produce, "Force replay"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "measurements"
        folder.mkdir()
        for case, trial in zip(cases, trials, strict=True):
            video = trial.pop("video")
            if video:
                d.require(case["parent"] in PAIR and case["scene"] == binding["scene"], "clip")
                (folder / f"p{case['parent']}.mp4").write_bytes(
                    base64.b64decode(video, validate=True)
                )
        rows, summary = describe(root, folder, binding, cases, trials)
        _csv(folder / "trials.csv", rows)
        data = lzma.compress(json.dumps(trials, allow_nan=False, separators=(",", ":")).encode())
        (folder / "forces.json.xz").write_bytes(data)
        logs.write(
            folder / "index.json",
            {
                "binding": binding,
                "seconds": elapsed,
                "partial_clock": partial,
                "sha256": sha256(data).hexdigest(),
                "summary": summary,
            },
        )
        d.require(not dest.exists(), "contact comparison already published")
        folder.rename(dest)
    return summary


def audit(root, dest, *, history=True):
    binding, cases = schedule(root, history)
    saved = logs.read(dest / "index.json")
    d.require(binding == saved["binding"], "contact comparison binding")
    data = dest / "forces.json.xz"
    d.require(sha256(data.read_bytes()).hexdigest() == saved["sha256"], "sample digest")
    with lzma.open(data) as f:
        blob = f.read(12 * 2**20 + 1)
        d.require(len(blob) <= 12 * 2**20, "sample size")
    rows, summary = describe(root, dest, binding, cases, json.loads(blob))
    d.require(summary == saved["summary"], "contact summary")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "trials.csv"
        _csv(copy, rows)
        d.require(copy.read_bytes() == (dest / "trials.csv").read_bytes(), "contact table")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "audit"))
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--no-history", action="store_true", help="audit a source export")
    args = parser.parse_args()
    if args.action == "collect":
        result = collect(args.root, args.out)
    else:
        result = audit(args.root, args.out, history=not args.no_history)
    print(result["trials"], "verified trajectories,", result["commands"], "commands")
    print(result["by_group"])


if __name__ == "__main__":
    main()
