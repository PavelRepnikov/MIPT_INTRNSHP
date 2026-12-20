"""Reconstruct the learned push from sensor replays and match every command it changed."""

import argparse
import multiprocessing
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

import numpy as np

from evaluator import recording, robot, rollout
from evaluator import simulator as sim
from search import logs

from .. import diagnose
from ..aperture import design as aperture
from ..aperture import fit
from ..policy import require
from . import design as d
from . import probe
from .controller import Pace, offset_mm

OUT = d.HERE / "decisions.json"
FIRST = 82


def initial_rotation(target):
    """The original transport orientation when the fit before command 74 fails."""
    x = target[:3, 0].copy()
    x[2] = 0
    size = np.linalg.norm(x)
    x = x / size if size >= 1e-6 else np.array([1.0, 0.0, 0.0])
    z = np.array([0.0, 0.0, -1.0])
    y = np.cross(z, x)
    y /= np.linalg.norm(y) + 1e-12
    return np.column_stack([np.cross(y, z), y, z])


class Drive:
    """Read-only observer of an activated rule. Recreate waypoints independently."""

    def __init__(self, observer):
        self.p = observer.pace
        self.relative = observer.relative.copy()
        self.target, self.half = observer.target, observer.half
        self.forward = self.target[:3, 0]
        self.cross = self.target[:3, 1:3]
        self.pre = self.target[:3, 3] - self.forward * (
            self.half[0] + observer.recipe["gap_mm"] / 1000
        )
        self.pre[2] = self.target[2, 3]
        self.rotation = (
            self.target[:3, :3] @ self.relative[:3, :3].T
            if observer.updated
            else initial_rotation(self.target)
        )
        self.offset = np.array([self.p.side10, self.p.up10])
        self.bias = self.cross @ self.offset / 10000
        self.log = []
        self.start = None

    def predict(self, obs, n):
        p = self.p
        q = np.array(obs.qpos, float)
        tick = n - FIRST
        if self.start is None:
            hand = robot.fk(q)
            accepted = None
            if (tick == 0 and p.looks) or (tick == p.wait // 2 and p.looks == 2):
                pose = robot.track_peg(obs, hand @ self.relative, self.half)
                accepted = pose is not None
                if accepted:
                    self.relative = np.linalg.inv(hand) @ pose
                    self.rotation = self.target[:3, :3] @ self.relative[:3, :3].T
            error = offset_mm(hand, self.relative, self.half, self.target) - self.offset / 10
            self.log.append({"command": n, "fit": accepted, "error_mm": error.tolist()})
            behind = self.pre - self.rotation @ self.relative[:3, 3] + self.bias
            if tick < p.wait and max(abs(error)) > p.tolerance10 / 10:
                advance = p.travel * (tick + 1) / (1000 * p.wait)
                extra = np.clip((p.gain10 / 10 - 1) * error, -30, 30)
                waypoint = behind + self.forward * advance - self.cross @ extra / 1000
                return robot.move(q, waypoint, self.rotation, grip=robot.CLOSE)
            self.start = n
            self.origin = behind + self.forward * (p.travel * tick / (1000 * p.wait))
            final = self.target[:3, 3] + self.forward * 0.004
            final[2] = self.target[2, 3]
            self.end = final - self.rotation @ self.relative[:3, 3] + self.bias
        step = n - self.start
        if step >= 17:
            return robot.gripper(robot.OPEN)
        alpha = min(1.0, (step + 1) / p.ramp)
        return robot.move(
            q, (1 - alpha) * self.origin + alpha * self.end, self.rotation, grip=robot.CLOSE
        )


class Replay(probe.Observer):
    def reset(self, *, seed, options):
        self.frame = None
        self.drive = None
        return super().reset(seed=seed, options=options)

    def step(self, action):
        n = self.before
        if n == FIRST:
            require(
                self.error is not None and max(abs(self.error)) >= self.pace.trigger, "activation"
            )
            self.drive = Drive(self)
        if n >= FIRST:
            expected = self.drive.predict(self.frame, n)
            require(np.array_equal(action, expected), f"reconstructed command {n}")
        result = super().step(action)
        if self.before >= FIRST:
            self.frame = sim.observe(result[0], False)
        return result


def chunk(job):
    folder, seeds, policy, settings, spec, recipe = job
    rows = {}
    with closing(sim.make_env(sim.PEG, False)) as raw:
        env = Replay(raw, folder, replay=True)
        env.recipe, env.fit_spec, env.pace = recipe, fit.Fit(**spec), Pace(**settings)
        for s in seeds:
            rec = diagnose.trajectory(folder, s, policy)
            episode = rollout.Episode(**rec["episode"])
            recording.replay(env, episode, rec["simulator"])
            drive = env.drive
            require(rec.get("end") is None and drive is not None and drive.log, "activated replay")
            rows[s] = {
                "seed": s,
                "episode": logs.digest(rec["episode"]),
                "success": int(episode.outcome == "success"),
                "commands_checked": len(episode.actions) - FIRST + 1,
                "before_mm": env.error.tolist(),
                "drive": drive.start,
                "readings": drive.log,
            }
    return rows


def build(root, workers):
    selected = logs.read(d.RECEIPTS["search"])["data"]
    test = logs.read(d.RECEIPTS["assessment"])
    parent = logs.read(d.HERE / "observations.json")
    policy = selected["programs"]["learned"]
    require(
        parent["panel"] == logs.digest(test)
        and policy == test["data"]["policies"]["learned"]["policy"],
        "same panel and program",
    )
    settings = selected["choice"]["learned"]["pace"]
    eligible = [
        r for r in parent["rows"] if r["lag_mm"] is not None and r["lag_mm"] >= settings["trigger"]
    ]
    seeds = [r["seed"] for r in eligible]
    spec = logs.read(aperture.RECEIPTS["search"])["data"]["choice"]["fit"]
    recipe = logs.read(aperture.LOCK)["challenger"]
    jobs = [
        (root / "assessment", seeds[i::workers], policy, settings, spec, recipe)
        for i in range(min(workers, len(seeds)))
    ]
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        output = {s: row for batch in pool.map(chunk, jobs) for s, row in batch.items()}
    for r in eligible:
        require(output[r["seed"]]["before_mm"] == r["error_mm"], "same estimate before timing")
    return {"parent": logs.digest(parent), "policy": policy, "rows": [output[s] for s in seeds]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "fresh decision path")
    data = build(args.root, args.workers)
    if args.verify:
        require(logs.read(args.out) == data, "same reconstructed timing decisions")
    else:
        logs.write(args.out, data)
    print("Push command distribution", dict(Counter(r["drive"] for r in data["rows"])))
    print("Commands checked", sum(r["commands_checked"] for r in data["rows"]))


if __name__ == "__main__":
    main()
