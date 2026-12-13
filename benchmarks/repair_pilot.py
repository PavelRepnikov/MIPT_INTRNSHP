"""Matched sensor-only diagnostic controls. Never seed a search with these policies."""

import argparse
import time
from pathlib import Path

import numpy as np

from evaluator import recording, robot
from evaluator import simulator as sim
from evaluator.rollout import run_episode
from evaluator.vision.geometry import pose, turn
from search import logs
from search.monitor import Monitor
from search.repair import peg, rules
from search.repair.tracking import Diagnosis
from search.resets import MatchedStarts

from .audit import _pose

SCENES = (0, 1, 2, 3, 17, 23, 42, 43)
# Offset along the peg as a fraction of half length, lateral error in meters.
CONTROLS = {"forward": (0.35, 0.0), "lateral": (-0.40, 0.025), "aligned": (-0.40, 0.0)}


class Control:
    """Hold alignment and timing fixed while changing a single factor from aligned."""

    def __init__(self, case):
        self.offset, self.error = CONTROLS[case]
        self.tick = 0
        self.stop = None

    def __call__(self, obs):
        if self.tick == 0:
            self.scene = peg.estimate(obs)
        self.tick += 1
        t = self.tick
        scene = self.scene
        if not scene or not scene.goals:
            return robot.gripper(robot.OPEN)
        half = scene.parts[0].half[0]
        # Tilt the wrist back so its forward camera is clear of the socket.
        grasp = pose([self.offset * half, 0, 0], turn(np.deg2rad(-48), 1) @ turn(np.pi, 0))
        target = scene.pickup @ grasp
        if t == 33:
            self.tool_from_peg = np.linalg.inv(robot.fk(obs.qpos)) @ scene.pickup
        if t <= 20 or 34 < t <= 44:
            target[2, 3] = 0.13
        elif t > 44:
            hand = robot.fk(obs.qpos)
            if t in (45, 62, 69):
                held = robot.track_peg(obs, hand @ self.tool_from_peg, scene.parts[0].half)
                if held is not None:
                    self.tool_from_peg = np.linalg.inv(hand) @ held
            goal = scene.goals[0]
            target = goal @ pose([0, self.error, 0]) @ np.linalg.inv(self.tool_from_peg)
            distance = max(0, half + 0.034 - max(0, t - 68) * 0.005)
            target[:3, 3] -= goal[:3, 0] * distance
            # Hold position on a sustained tracking error instead of driving
            # the fingers through the fixture.
            lag = (target[:3, 3] - hand[:3, 3]) @ goal[:3, 0]
            if t > 72 and self.stop is None and lag > 0.012:
                self.stop = hand[:3, 3]
            if self.stop is not None:
                target[:3, 3] = self.stop
        return robot.move(
            obs.qpos, target[:3, 3], target[:3, :3], grip=robot.OPEN if t <= 28 else robot.CLOSE
        )


class ContactAudit(MatchedStarts):
    """Evaluator-only contact ledger. Policies and the edit rule cannot read it."""

    def reset(self, **kwargs):
        self.touches = {}
        self.tick = 0
        return super().reset(**kwargs)

    def step(self, action):
        result = self.env.step(action)
        self.tick += 1
        for contact in self.unwrapped.scene.get_contacts():
            if not any(np.linalg.norm(p.impulse) > 1.0e-6 for p in contact.points):
                continue
            names = [body.entity.name for body in contact.bodies]
            if not any("box_with_hole" in k for k in names):
                continue
            for name in names:
                if "box_with_hole" not in name:
                    key = "peg" if "_peg_" in name else name
                    self.touches.setdefault(key, self.tick)
        return result


def held_error(track, obs, truth):
    """Evaluator-only residual of an already accepted sensor fit."""
    measured = robot.fk(obs.qpos) @ np.linalg.inv(track.last)
    delta = np.linalg.inv(measured) @ truth
    angle = np.arccos(np.clip((np.trace(delta[:3, :3]) - 1) / 2, -1.0, 1.0))
    return [float(1000 * np.linalg.norm(delta[:3, 3])), float(np.rad2deg(angle))]


def episode(env, case, seed):
    baseline = Monitor(sim.PEG)
    observer = Diagnosis(sim.PEG)
    residuals = []
    samples = 0

    def frame(obs):
        nonlocal samples
        baseline(obs)
        observer(obs)
        if observer.track.last_tick == observer.tick:
            samples += 1
            if observer.track.accepted > len(residuals):
                residuals.append(held_error(observer.track, obs, _pose(env.unwrapped.peg)))

    ep = run_episode(env, Control(case), seed=seed, on_frame=frame)
    if ep.outcome not in ("truncated", "success"):
        raise ValueError(f"{case} on scene {seed} stopped with {ep.outcome}")
    diagnosis, cost = observer.finish(ep.outcome, baseline.report())
    record = recording.record(ep, sim.metadata(env, False), f"diagnostic:{case}", 5.0)
    record.update(
        diagnosis=diagnosis,
        monitor=baseline.report(),
        cost=cost,
        capture=env.capture,
        contacts=env.touches,
        samples=samples,
        residuals=residuals,
    )
    return record


def summarize(records):
    trials = [
        {
            "seed": r["episode"]["seed"],
            "feedback": {"outcome": r["episode"]["outcome"], "diagnosis": r["diagnosis"]},
        }
        for r in records
    ]
    vote = rules.review(trials)
    fingers = {
        r["episode"]["seed"]
        for r in records
        if any(
            "finger" in k and v < r["contacts"].get("peg", np.inf) for k, v in r["contacts"].items()
        )
    }
    support = {
        t["seed"]
        for t in trials
        if t["feedback"]["diagnosis"].get("clearance", {}).get("result") == "redirect"
    }
    residuals = [pair for r in records for pair in r["residuals"]]
    scenes = [
        {
            **t,
            "steps": len(r["episode"]["actions"]),
            "contacts": r["contacts"],
            "milestones": r["episode"]["milestones"],
            "ik_calls": r["cost"]["ik_calls"],
            "actions": logs.digest(r["episode"]["actions"]),
            "states": logs.digest(r["episode"]["state_hashes"]),
        }
        for t, r in zip(trials, records, strict=True)
    ]
    return {
        "successes": sum(r["success"] for r in records),
        "finger_contacts": sum(any("finger" in k for k in r["contacts"]) for r in records),
        "finger_first": sorted(fingers),
        "grasp_votes": sorted(support),
        "held_fits": {
            "attempts": sum(r["samples"] for r in records),
            "accepted": len(residuals),
            "median_max_mm_deg": (
                np.percentile(residuals, [50, 100], axis=0).round(3).tolist() if residuals else None
            ),
        },
        "evidence": vote,
        "permission": {c: rules.permission(c, vote) for c in rules.CONDITIONS},
        "scenes": scenes,
    }


def run(root, video_scene=None):
    if video_scene is not None and video_scene not in SCENES:
        raise ValueError("Choose a development scene in the pilot")
    root.mkdir(exist_ok=False, parents=True)
    env = ContactAudit(sim.make_env(sim.PEG, False), root)
    results = {}
    timing = {}
    try:
        for case in CONTROLS:
            start = time.perf_counter()
            folder = root / case
            folder.mkdir()
            rows = []
            for seed in SCENES:
                data = episode(env, case, seed)
                logs.write(folder / f"{seed}.json", data)
                rows.append(data)
            timing[case] = {
                "seconds": time.perf_counter() - start,
                "geometry_s": sum(r["cost"]["geometry_s"] for r in rows),
            }
            result = results[case] = summarize(rows)
            print(case, {k: v for k, v in result.items() if k != "scenes"}, flush=True)
    finally:
        env.close()

    start = time.perf_counter()
    env = ContactAudit(sim.make_env(sim.PEG, False), root, replay=True)
    try:
        for case in CONTROLS:
            for seed in SCENES:
                path = root / case / f"{seed}.json"
                saved, meta = recording.read(path, expected_policy=f"diagnostic:{case}")
                recording.replay(
                    env, saved, meta, path.with_suffix(".mp4") if seed == video_scene else None
                )
                if env.touches != logs.read(path)["contacts"]:
                    raise ValueError(f"Different contacts on replay for {case} scene {seed}")
    finally:
        env.close()
    timing["verification_s"] = time.perf_counter() - start
    logs.write(root / "timing.json", timing)
    logs.write(root / "summary.json", results)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--video-scene", type=int, choices=SCENES)
    args = parser.parse_args()
    result = run(args.output, args.video_scene)
    if args.reference and result != logs.read(args.reference):
        raise ValueError("Results differ from the saved controls")
    print("Verified", len(CONTROLS) * len(SCENES), "episodes, contacts and action histories.")


if __name__ == "__main__":
    main()
