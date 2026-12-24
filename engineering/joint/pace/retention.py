"""Replay the shared pickup and carry. Diagnostic geometry stays in the evaluator."""

import argparse
import math
import multiprocessing
import tempfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

import numpy as np

from evaluator import recording, robot, rollout
from evaluator import simulator as sim
from report.diagnostics import _csv
from search import logs

from .. import diagnose
from ..aperture import design as aperture
from ..aperture import fit
from ..policy import require
from . import design as d
from . import probe

# Numbers refer to the NEXT command. All observations precede any timing change.
BEFORE = (35, 46, 61, 74, 82)
OUT = d.HERE / "retention.csv"


def degrees_below(hand, axis):
    """Signed angle of the peg out of the plane of the hand. Tool Z points down."""
    down = float(hand[:3, 2] @ axis)
    return math.degrees(math.asin(min(1.0, max(-1.0, down))))


class Retention(probe.Observer):
    def reset(self, **kw):
        raw, info = super().reset(**kw)
        self.samples = {}
        return raw, info

    def step(self, action):
        result = super().step(action)
        n = self.before
        if n in BEFORE:
            obs = sim.observe(result[0], False)
            hand = robot.fk(np.array(obs.qpos, float))
            tracked = None
            if self.closure is not None:
                expected = hand @ (np.linalg.inv(self.closure) @ self.pose)
                tracked = robot.track_peg(obs, expected, self.half) is not None
            # Query evaluator geometry only after recording the sensor-only fit.
            base = self.unwrapped
            axis = sim.array(base.peg.pose.to_transformation_matrix())[0, :3, 0]
            self.samples[n] = {
                "gap_mm": round(float(sum(obs.qpos[-2:])) * 1000, 3),
                "fit": None if tracked is None else int(tracked),
                "held": int(base.agent.is_grasping(base.peg).item()),
                "down_deg": round(degrees_below(hand, axis), 3),
            }
        return result


def summarize(index, env, ref, rec):
    """Check all published parent observations before reporting extra measurements."""
    ep = rec["episode"]
    require(
        ref["seed"] == ep["seed"]
        and ref["episode"] == logs.digest(ep)
        and ref["success"] == int(ep["outcome"] == "success")
        and ref["target"] == (env.target is not None)
        and ref["updated"] == env.updated
        and rec["end"] is None
        and tuple(env.samples) == BEFORE,
        "retention replay",
    )
    err = None if env.error is None else env.error.tolist()
    require(
        ref["error_mm"] == err
        and ref["lag_mm"] == (None if err is None else max(map(abs, err)))
        and (not ref["target"] or env.samples[74]["fit"] == int(ref["updated"])),
        "published wrist and alignment estimates",
    )
    half = env.half if env.measurement is not None else None
    return {
        "layout": index,
        "seed": ref["seed"],
        "length_mm": None if half is None else round(float(half[0]) * 2000, 3),
        "width_mm": None if half is None else round(float(half[1]) * 2000, 3),
        "target": int(ref["target"]),
        **{f"{k}_{n}": v for n, sample in env.samples.items() for k, v in sample.items()},
        "tip_z_mm_82": round(1000 * rec["tip"][80][2], 3),
    }


def chunk(job):
    folder, refs, policy, spec, recipe = job
    result = []
    with closing(sim.make_env(sim.PEG, False)) as raw:
        env = Retention(raw, folder, replay=True)
        env.recipe, env.fit_spec = recipe, fit.Fit(**spec)
        for index, ref in refs:
            rec = diagnose.trajectory(folder, ref["seed"], policy)
            recording.replay(env, rollout.Episode(**rec["episode"]), rec["simulator"])
            result.append(summarize(index, env, ref, rec))
            if len(result) % 64 == 0:
                print(f"Verified {len(result)} / {len(refs)} pickups in one worker")
    return result


def build(root, workers):
    lock = logs.read(d.LOCK)
    refs = logs.read(d.HERE / "observations.json")
    require(
        refs["registration"] == logs.digest(lock)
        and refs["panel"] == logs.digest(logs.read(d.RECEIPTS["assessment"]))
        and refs["policy"] == lock["programs"]["parent"]
        and [row["seed"] for row in refs["rows"]] == lock["plan"]["assessment"],
        "timing panel",
    )
    spec = logs.read(aperture.RECEIPTS["search"])["data"]["choice"]["fit"]
    recipe = logs.read(aperture.LOCK)["challenger"]
    rows = list(enumerate(refs["rows"], 1))
    jobs = [
        (root / "assessment", rows[i::workers], refs["policy"], spec, recipe)
        for i in range(workers)
    ]
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        return sorted(
            (r for part in pool.map(chunk, jobs) for r in part), key=lambda r: r["layout"]
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "new output file")
    rows = build(args.root, args.workers)
    if args.verify:
        with tempfile.TemporaryDirectory() as tmp:
            check = Path(tmp) / "retention.csv"
            _csv(check, rows)
            require(check.read_bytes() == args.out.read_bytes(), "pickup diagnostics")
    else:
        _csv(args.out, rows)
    print(f"Matched {len(rows):,} parent attempts and their wrist estimates")


if __name__ == "__main__":
    main()
