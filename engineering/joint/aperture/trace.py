"""Replay the eligible challenger attempts and project public camera rays for the viewer."""

import argparse
from contextlib import closing
from dataclasses import astuple
from pathlib import Path

import numpy as np

from evaluator import recording, robot, rollout
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from .. import diagnose
from ..policy import require
from . import design as d
from . import fit, publish

OUT = d.HERE / "rays.json"


def display(frames, aim, half):
    """Keep the original coordinates and round only the dots shown in the viewer."""
    good = [inside for _, inside, _ in frames if len(inside)]
    if aim is not None:
        center = aim
    elif good:
        pts = np.concatenate(good)
        center = (pts.min(0) + pts.max(0)) / 2
    else:
        center = np.array([0, half[0] * 1000])
    extent = max([48, *[np.max(abs(pts - center)) + 6 for pts in good]])

    def visible(points):
        dots = points[(abs(points - center) <= extent).all(1)]
        return np.rint(dots * 10).astype(int).ravel().tolist()

    return {
        "center": center.round(3).tolist(),
        "half_view": round(float(extent), 2),
        "radius": round(float(half[1] * 1000 + 3), 3),
        "aim": None if aim is None else aim.round(3).tolist(),
        "frames": [
            {"step": n, "passing": visible(inside), "surface": visible(solid)}
            for n, inside, solid in frames
        ],
    }


class Readings:
    """Apply the exact estimator to the replayed camera images. Score nothing here."""

    point_cloud = staticmethod(robot.point_cloud)

    def __init__(self, spec):
        self.spec = spec
        self.steps = fit.WINDOWS[spec.window]
        self.n = 0
        self.frames = []
        self.reason = "none"

    def peg_opening(self, *args, square=False):
        result = robot.peg_opening(*args, square=square)
        if result is not None:
            self.reason = "square" if square else "full"
        return result

    def observe(self, obs):
        self.n += 1
        if self.n == 1:
            lm = robot.landmarks(obs, "peg")
            require(fit.eligible(obs), "opening initially missing")
            self.memory = {"face": lm["face"], "peg_half": lm["half"], "target": None}
            self.act = fit.with_measurement(
                lambda _: None, self.memory, astuple(self.spec), self.steps, self
            )
        if self.n > self.steps[-1] or self.memory["target"] is not None:
            return
        if self.n in self.steps:
            inside, solid = fit.rays(
                obs.cameras["base_camera"],
                self.memory["face"],
                self.memory["peg_half"],
                self.spec.depth10,
                self.point_cloud,
            )
            self.frames.append((self.n, inside, solid))
        self.act(obs)
        if self.memory["target"] is not None and self.reason == "none":
            self.reason = fit.RULES[self.spec.rule]

    def packet(self):
        target, face = self.memory["target"], self.memory["face"]
        aim = None
        if target is not None:
            aim = 1000 * (face[:3, 1:3].T @ (target[:3, 3] - face[:3, 3]))
        return {
            "method": self.reason,
            **display(self.frames, aim, self.memory["peg_half"]),
        }


class Observed(MatchedStarts):
    """Observe the public frame before each action while the replay checks all physics."""

    def reset(self, *, seed, options):
        frame, info = super().reset(seed=seed, options=options)
        self.observer.observe(frame)
        return frame, info

    def step(self, action):
        values = self.env.step(action)
        if self.observer.n < self.observer.steps[-1]:
            self.observer.observe(sim.observe(values[0], False))
        return values


def midpoint(env, folder, seed, original, control, mark):
    """Reconstruct the fixed comparator separately from its own recorded trajectory."""
    data = diagnose.trajectory(folder, seed, control)
    r = data["episode"]
    require(
        r["actions"][:46] == original["actions"][:46]
        and r["state_hashes"][:47] == original["state_hashes"][:47]
        and (r["outcome"] == "success") == (mark == "W"),
        "same pickup for midpoint",
    )
    env.observer = Readings(fit.Fit(1))
    recording.replay(env, rollout.Episode(**r), data["simulator"])
    comparison = env.observer.packet()
    return {
        "policy": control,
        "episode": logs.digest(r),
        "aim": comparison["aim"],
        "method": comparison["method"],
        "outcome": mark,
    }


def build(root):
    lock, selection, primary, assessment = publish.content()
    program = assessment["data"]["policies"]["selected"]
    source = primary["data"]["policies"]["selected"]
    chosen = fit.Fit(**selection["data"]["choice"]["fit"])
    rows = []
    folder = root / "assessment"
    if assessment["data"]["eligible"]:
        control = assessment["data"]["controls"]["center"]
        with closing(sim.make_env(sim.PEG, False)) as raw:
            env = Observed(raw, folder, replay=True)
            for j, s in enumerate(assessment["data"]["eligible"]):
                index = lock["plan"]["assessment"].index(s)
                result = diagnose.trajectory(folder, s, program["policy"])
                env.observer = Readings(chosen)
                episode = rollout.Episode(**result["episode"])
                recording.replay(env, episode, result["simulator"])
                reading = env.observer.packet()
                other = midpoint(
                    env, folder, s, result["episode"], control["policy"], control["outcomes"][j]
                )
                rows.append(
                    {
                        "seed": s,
                        "layout": index + 1,
                        "original": source["outcomes"][index],
                        "repaired": program["outcomes"][index],
                        "steps": len(episode.actions),
                        "episode": logs.digest(result["episode"]),
                        **reading,
                        "midpoint": other,
                    }
                )
                print(
                    f"Verified layout {index + 1} · {len(rows)} / {len(assessment['data']['eligible'])}",
                    flush=True,
                )
    return {
        "assessment": logs.digest(assessment),
        "program": program["policy"],
        "spec": selection["data"]["choice"]["fit"],
        "examples": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "new trace destination")
    data = build(args.root)
    if args.verify:
        require(logs.read(args.out) == data, "same observed rays")
    else:
        logs.write(args.out, data)
    print("Replayed", len(data["examples"]), "guarded attempts")


if __name__ == "__main__":
    main()
