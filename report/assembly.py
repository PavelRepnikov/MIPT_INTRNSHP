"""Audit the insert's actual position in every D2 episode with a first-stage event."""

import argparse
import csv
import json
import tempfile
from contextlib import closing
from itertools import product
from pathlib import Path

import numpy as np

from evaluator import recording
from evaluator import simulator as sim
from experiments import records
from search.resets import MatchedStarts

from . import discovery, evidence

# The bottom layer of nine adjacent 34 mm cubes is one 102 x 102 x 34 mm foot.
# Body coordinates in mm, ring centered on its 38 mm vertical thickness.
FOOT = np.array(list(product((-51, 51), (-51, 51), (-51, -17))))
RIM = 19
HALF_OPENING = 57


def _check_shapes(env):
    """Check that the collision boxes in the replay match the D2 dimensions."""
    model = env.sim.model
    ring = [
        (x, y, 0) for x, y in product(range(-76, 77, 38), repeat=2) if max(abs(x), abs(y)) == 76
    ]
    plate = [(x, y, -34) for x, y in product((-34, 0, 34), repeat=2)]
    fin = [(0, y, z) for y in (-34, 0, 34) for z in (0, 34)]
    for obj, expected, size in ((env.base, ring, 19), (env.piece_1, plate + fin, 17)):
        ids = [model.geom_name2id(name) for name in obj.contact_geoms]
        xyz = 1000 * model.geom_pos[ids]
        centers = sorted(map(tuple, np.round(xyz, 5)))
        if (
            centers != sorted(expected)
            or not np.allclose(model.geom_size[ids] * 1000, size)
            or not np.allclose(model.geom_quat[ids], [1, 0, 0, 0])
        ):
            raise ValueError(f"Different D2 geometry for {obj.name}")


def measure(base, insert, base_rotation, insert_rotation):
    """Express all eight corners in ring coordinates, independent of world orientation."""
    displacement = (np.asarray(insert) - np.asarray(base)) * 1000
    corners = (FOOT @ insert_rotation.T + displacement) @ base_rotation
    return {
        "center_xy_mm": round(float(np.linalg.norm(displacement[:2])), 4),
        "side_margin_mm": round(float(HALF_OPENING - np.abs(corners[:, :2]).max()), 4),
        "bottom_above_rim_mm": round(float(corners[:, 2].min() - RIM), 4),
        "top_above_rim_mm": round(float(corners[:, 2].max() - RIM), 4),
    }


class FitReplay(MatchedStarts):
    """This observer reads evaluator state during action replay only."""

    def reset(self, **kwargs):
        self.trace = []
        result = super().reset(**kwargs)
        _check_shapes(self.unwrapped.native)
        return result

    def step(self, action):
        result = self.env.step(action)
        env = self.unwrapped.native
        a, b = (env.obj_body_id[k] for k in ("base", "piece_1"))
        pos, rot = env.sim.data.body_xpos, env.sim.data.body_xmat
        self.trace.append(
            {
                "native_first": int(env._check_first_piece_is_assembled()),
                **measure(pos[a], pos[b], rot[a].reshape(3, 3), rot[b].reshape(3, 3)),
            }
        )
        return result


def _cases(root):
    manifest, result = records.results(root)
    scenes = manifest["spec"]["tasks"][sim.ASSEMBLY]
    for job in result["jobs"]:
        if job["task"] != sim.ASSEMBLY:
            continue
        for panel, at, batch, folder in discovery._batches(root, job):
            for seed in scenes[panel]:
                path = folder / f"{seed}.json"
                if not path.is_file():
                    continue
                episode, meta = recording.read(path, expected_policy=batch["policy"])
                if "first_piece_assembled" not in episode.milestones:
                    continue
                fields = {
                    "search": job["seed"],
                    "panel": panel,
                    "checkpoint": at or "",
                    "slot": batch["slot"],
                    "scene": seed,
                }
                yield fields, episode, meta


def _identity(fields, episode, i):
    return {**fields, "action": i, "state_sha256": episode.state_hashes[i]}


def collect(root, videos=None):
    if videos:
        videos.mkdir(parents=True)
    rows = []
    with closing(
        FitReplay(sim.make_env(sim.ASSEMBLY, False), root / "panels" / sim.ASSEMBLY, replay=True)
    ) as env:
        for fields, episode, meta in _cases(root):
            clip = "assembly-{search}-{slot}-{scene}.mp4".format(**fields)
            recording.replay(env, episode, meta, videos / clip if videos else None)
            for i, measured in enumerate(env.trace, 1):
                rows.append({**_identity(fields, episode, i), **measured})
    return rows


def verify(root, path):
    """Bind the time series to the first and lost milestones and the exact physical states."""
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    offset = 0
    summaries = []
    for fields, episode, _ in _cases(root):
        n = len(episode.actions)
        trace = rows[offset : offset + n]
        if len(trace) != n:
            raise ValueError("Incomplete D2 sequence")
        offset += n
        passed = []
        fits = []
        below = []
        for i, row in enumerate(trace, 1):
            if any(row[k] != str(v) for k, v in _identity(fields, episode, i).items()):
                raise ValueError("D2 state sequence differs from the original episode")
            if row["native_first"] not in ("0", "1"):
                raise ValueError("Invalid native predicate")
            x, side, lo, hi = (
                float(row[k])
                for k in (
                    "center_xy_mm",
                    "side_margin_mm",
                    "bottom_above_rim_mm",
                    "top_above_rim_mm",
                )
            )
            if not np.isfinite([x, side, lo, hi]).all() or x < 0 or lo > hi:
                raise ValueError("Invalid D2 geometry record")
            if row["native_first"] == "1":
                if x > 20:
                    raise ValueError("Center outside D2 tolerance")
                passed.append(i)
                if side >= 0 and -2 * RIM <= hi <= 0:
                    below.append(i)
                    if lo >= -2 * RIM:
                        fits.append(i)
        stages = episode.milestones
        if not passed or passed[0] != stages["first_piece_assembled"]:
            raise ValueError("First D2 event differs from the episode")
        lost = next(
            (i for i in range(passed[0] + 1, n + 1) if trace[i - 1]["native_first"] == "0"), None
        )
        if lost != stages.get("lost_insert"):
            raise ValueError("First D2 loss differs from the episode")
        summaries.append(
            {
                **fields,
                "first": passed[0],
                "last": passed[-1],
                "passed": len(passed),
                "inside_below_rim": len(below),
                "contained": len(fits),
                "first_contained": fits[0] if fits else None,
            }
        )
    if not offset or offset != len(rows):
        raise ValueError("Expected all D2 episodes with a first event")
    return summaries


def save(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("--output", type=Path, help="write new geometry measurements")
    option.add_argument("--reference", type=Path, help="replay and compare every measurement")
    parser.add_argument("--videos", type=Path, help="render all matching episodes to a new folder")
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "search"
        evidence.unpack(args.archive, root)
        actual = Path(work) / "fit.csv"
        save(actual, collect(root, args.videos))
        summary = verify(root, actual)
        if args.reference and args.reference.read_bytes() != actual.read_bytes():
            raise ValueError("Measurements differ from the D2 replay")
        if args.output:
            with args.output.open("xb") as stream:
                stream.write(actual.read_bytes())
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
