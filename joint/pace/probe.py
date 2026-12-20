"""Replay a parent attempt and reconstruct the public tip estimate before command 82."""

import argparse
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from dataclasses import astuple
from pathlib import Path
from statistics import median

import numpy as np

from evaluator import recording, robot, rollout
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from .. import diagnose
from ..aperture import design as aperture
from ..aperture import fit
from ..policy import require
from ..route import design as route
from . import design as d
from .controller import offset_mm


class Observer(MatchedStarts):
    """The replay uses stored commands. Only read sensor observations in this wrapper."""

    def reset(self, *, seed, options):
        obs, info = super().reset(seed=seed, options=options)
        lm = robot.landmarks(obs, "peg")
        self.before = 1
        self.closure = None
        self.updated = False
        self.error = None
        self.target = None
        self.measurement = None
        if lm is None or lm["face"] is None:
            return obs, info
        self.pose, self.half = lm["pose"], lm["half"]
        target = lm["target"]
        if target is None:
            target = robot.peg_opening(obs, lm["face"], self.half, square=True)
        self.memory = {"face": lm["face"], "peg_half": self.half, "target": target}
        self.measurement = fit.with_measurement(
            lambda frame: None,
            self.memory,
            astuple(self.fit_spec),
            fit.WINDOWS[self.fit_spec.window],
            robot,
        )
        self.measurement(obs)
        return obs, info

    def observe(self, obs):
        n = self.before
        if n <= 46:
            self.measurement(obs)
        if n == 35:
            self.closure = robot.fk(np.array(obs.qpos, dtype=float))
        if n == 74 and self.memory["target"] is not None:
            self.target = self.memory["target"].copy()
            correction = np.array([self.recipe[k] for k in ("side10", "up10")]) / 10000
            self.target[:3, 3] += self.target[:3, 1:3] @ correction
            self.relative = np.linalg.inv(self.closure) @ self.pose
            hand = robot.fk(np.array(obs.qpos, dtype=float))
            pose = robot.track_peg(obs, hand @ self.relative, self.half)
            self.updated = pose is not None
            if self.updated:
                self.relative = np.linalg.inv(hand) @ pose
            else:
                # The original grasp computes the transform explicitly at closure.
                axes = self.closure[:3, :3].T
                self.relative[:3, :3] = axes @ self.pose[:3, :3]
                self.relative[:3, 3] = axes @ (self.pose[:3, 3] - self.closure[:3, 3])
        if n == 82 and self.target is not None:
            hand = robot.fk(np.array(obs.qpos, dtype=float))
            self.error = offset_mm(hand, self.relative, self.half, self.target)

    def step(self, action):
        result = self.env.step(action)
        self.before += 1
        if self.measurement is not None and (self.before <= 46 or self.before in (74, 82)):
            self.observe(sim.observe(result[0], False))
        return result


def chunk(job):
    folder, seeds, policy, probe, recipe = job
    result = {}
    with closing(sim.make_env(sim.PEG, False)) as raw:
        env = Observer(raw, folder, replay=True)
        env.recipe, env.fit_spec = recipe, fit.Fit(**probe)
        for seed in seeds:
            rec = diagnose.trajectory(folder, seed, policy)
            episode = rollout.Episode(**rec["episode"])
            recording.replay(env, episode, rec["simulator"])
            error = env.error if rec.get("end") is None else None
            result[seed] = {
                "seed": seed,
                "episode": logs.digest(rec["episode"]),
                "success": int(episode.outcome == "success"),
                "target": env.target is not None,
                "updated": env.updated,
                "error_mm": None if error is None else error.tolist(),
                "lag_mm": None if error is None else float(np.max(abs(error))),
            }
            if len(result) % 32 == 0:
                print(f"Verified {len(result)} / {len(seeds)} attempts in one replay worker")
    return result


def build(root, development, workers):
    lock = logs.read(d.LOCK)
    plan = lock["plan"]
    if development:
        scenes = plan["groups"][0]["screen"]
        folder = root / "search"
        policy = lock["programs"]["challenger"]
        receipt = lock["calibration"]
    else:
        scenes = plan["assessment"]
        folder = root / "assessment"
        policy = lock["programs"]["parent"]
        receipt = logs.digest(logs.read(d.RECEIPTS["assessment"]))
    spec = logs.read(aperture.RECEIPTS["search"])["data"]["choice"]["fit"]
    recipe = logs.read(aperture.LOCK)["challenger"]
    jobs = [(folder, scenes[i::workers], policy, spec, recipe) for i in range(workers)]
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        results = {s: item for part in pool.map(chunk, jobs) for s, item in part.items()}
    return {
        "registration": logs.digest(lock),
        "panel": receipt,
        "policy": policy,
        "rows": [results[s] for s in scenes],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true", help="replay the calibration subset")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root = args.root or (route.ROOT if args.development else d.ROOT)
    path = args.out or d.HERE / ("development.json" if args.development else "observations.json")
    require(args.verify or not path.exists(), "fresh observations path")
    data = build(root, args.development, args.workers)
    if args.verify:
        require(logs.read(path) == data, "same reconstructed timing observations")
    else:
        logs.write(path, data)
    for result in (0, 1):
        values = [
            r["lag_mm"] for r in data["rows"] if r["success"] == result and r["lag_mm"] is not None
        ]
        if values:
            print(
                "Success" if result else "Miss",
                len(values),
                "median",
                round(median(values), 2),
                "at least 20 mm",
                sum(x >= 20 for x in values),
            )


if __name__ == "__main__":
    main()
