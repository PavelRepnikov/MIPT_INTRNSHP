"""Measure peg-head approach from recorded actions without re-executing any controller."""

import argparse
import json
import lzma
import multiprocessing as mp
import os
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from evaluator import recording
from evaluator import simulator as sim
from experiments import records
from report.approach import gap_mm
from report.diagnostics import _csv, _json
from search import logs
from search.resets import MatchedStarts

from . import changes, collect, metrics
from . import protocol as p
from .observations import Study
from .protocol import require

CACHE = p.ROOT.with_name(p.ID + "-geometry")
OUTPUT = p.HERE / "geometry"
_env = None


@dataclass(frozen=True)
class Case:
    pair: int
    slot: int
    arm: str
    index: int
    scene: int
    outcome: str
    policy: str

    @property
    def key(self):
        return f"{self.slot:04}-{self.arm}-{self.scene}"

    @property
    def path(self):
        return p.ROOT / "test" / collect.key(self.slot, self.arm) / f"{self.scene}.json"


def catalogue(study):
    """Preserve every fault cleared by deployment, and every observed success."""
    cases = {}
    links = []
    for i, slot in enumerate(study.pairs, 1):
        for j, scene in enumerate(study.scenes, 1):

            def case(arm, i=i, slot=slot, j=j, scene=scene):
                return Case(
                    i,
                    slot,
                    arm,
                    j,
                    scene,
                    study.assessment[slot, arm][j - 1],
                    study.rows[slot, arm]["policy"],
                )

            base = case("parent")
            if base.outcome == "success":
                cases[base.key] = base
            for arm in p.ARMS:
                revision = case(arm)
                cleared = (
                    study.gates[slot][arm] == "adopt"
                    and base.outcome in metrics.ERRORS
                    and revision.outcome not in (*metrics.ERRORS, *metrics.MISSING)
                )
                if cleared or revision.outcome == "success":
                    require(
                        revision.policy and base.outcome not in metrics.MISSING,
                        "paired observation",
                    )
                    cases[base.key] = base
                    cases[revision.key] = revision
                    links.append((base.key, revision.key, "cleared" if cleared else "win"))
    return cases, links


class Tracking:
    def __init__(self, env):
        self.env = env

    def __getattr__(self, name):
        return getattr(self.env, name)

    def reset(self, **kwargs):
        result = self.env.reset(**kwargs)
        self.trace = {
            "radius": self.unwrapped.box_hole_radii.item(),
            "half": self.unwrapped.peg_half_sizes[0, 0].item(),
            "xyz_m": [],
        }
        return result

    def step(self, action):
        result = self.env.step(action)
        info = result[-1]
        point = sim.array(info["peg_head_pos_at_hole"])[0].tolist()
        require(
            bool(info["success"].item()) == (gap_mm(point, self.trace["radius"]) == 0),
            "native peg predicate",
        )
        self.trace["xyz_m"].append(point)
        return result


def initialize():
    global _env
    _env = Tracking(
        MatchedStarts(sim.make_env(sim.PEG, False), p.ROOT / "test" / sim.PEG, replay=True)
    )


def original(case):
    item = logs.read(case.path)
    ep = item["episode"]
    require(
        ep["seed"] == case.scene
        and ep["outcome"] == case.outcome
        and item["policy"] == case.policy,
        "original assessment address",
    )
    return item


def playback(job):
    case, folder = job
    saved = original(case)
    episode, meta = recording.read(case.path, expected_policy=case.policy)
    recording.replay(_env, episode, meta)
    result = {**_env.trace, "original": logs.digest(saved)}
    measurement(episode.outcome, episode.milestones, len(episode.actions), result)
    logs.write(folder / (case.key + ".json"), result)
    return case.key


def record(study, cache, workers):
    cases, _ = catalogue(study)
    require(1 <= workers <= 8, "geometry worker count")
    cache.mkdir(parents=True, exist_ok=True)
    identity = {
        "assessment": study.receipts["test"],
        "workers": workers,
        "code": records.file_hash(Path(__file__)),
        "measurement": records.file_hash(p.PROJECT / "report/approach.py"),
    }
    with logs.locked(cache):
        manifest = cache / "manifest.json"
        if not manifest.exists():
            logs.write(manifest, identity)
        require(logs.read(manifest) == identity, "motion cache")
        folder = cache / "episodes"
        folder.mkdir(exist_ok=True)
        jobs = [(v, folder) for k, v in cases.items() if not (folder / (k + ".json")).exists()]
        if not jobs:
            return
        with (
            records.ActiveTimer(cache) as timer,
            ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=initialize
            ) as pool,
        ):
            for i, k in enumerate(pool.map(playback, jobs), 1):
                require(k == jobs[i - 1][0].key, "action replay order")
                if i % 100 == 0 or i == len(jobs):
                    timer.checkpoint()
                    print(
                        "Recorded commands",
                        i,
                        "of",
                        len(jobs),
                        round(timer.active_s, 1),
                        "s",
                        flush=True,
                    )


def measurement(outcome, milestones, steps, trace):
    points = trace["xyz_m"]
    radius, half = trace["radius"], trace["half"]
    require(len(points) == steps and 0 < radius < half, "geometry parameters")
    distances = [gap_mm(pt, radius) for pt in points]
    wins = [i for i, v in enumerate(distances, 1) if v == 0]
    require(wins == ([steps] if outcome == "success" else []), "replayed success time")
    depth = [i for i, (x, _, _) in enumerate(points, 1) if x >= -0.015]
    transverse = [i for i, (_, y, z) in enumerate(points, 1) if max(abs(y), abs(z)) <= radius]
    inside = [i for i in transverse if points[i - 1][0] >= -half]
    require((inside[0] if inside else None) == milestones.get("entered"), "aperture time")
    require((set(depth) & set(transverse)) == set(wins), "simultaneous criteria")
    k = distances.index(min(distances)) if steps else None
    return {
        "steps": steps,
        "nearest_mm": distances[k] if steps else None,
        "nearest_step": k + 1 if steps else None,
        "terminal_mm": distances[-1] if steps else None,
        "any_depth": int(bool(depth)),
        "any_transverse": int(bool(transverse)),
        "separate": int(bool(depth and transverse and not wins)),
        "entered": milestones.get("entered"),
        "aligned_gap_mm": min((distances[i - 1] for i in inside), default=None),
    }, distances


def paired(a, b, row, distances, comparison, kind):
    n = row[a]["steps"]
    prior = row[a]["nearest_mm"]
    prefix = min(distances[b][:n]) if n and len(distances[b]) >= n else None
    if comparison["continuation"]:
        require(prefix == prior, "unchanged physical prefix")
    return {
        "role": kind,
        "original": a,
        "revised": b,
        "parent_steps": n,
        "parent_nearest_mm": prior,
        "matched_nearest_mm": prefix,
        "continuation": comparison["continuation"],
        "suffix_arm_steps": comparison["suffix_arm_steps"],
        **row[b],
    }


def distribution(numbers):
    return (
        {"count": len(numbers), "min": min(numbers), "median": median(numbers), "max": max(numbers)}
        if numbers
        else {"count": 0}
    )


def compare(rows, key):
    pairs = [
        (r["parent_nearest_mm"], r[key])
        for r in rows
        if r["parent_nearest_mm"] is not None and r[key] is not None
    ]
    return {
        "pairs": len(pairs),
        "closer": sum(x > y for x, y in pairs),
        "tied": sum(x == y for x, y in pairs),
        "farther": sum(x < y for x, y in pairs),
        "change_mm": distribution([y - x for x, y in pairs]),
    }


def summary(rows):
    inside = [r for r in rows if r["entered"] is not None]
    return {
        "starts": len(rows),
        "programs": len({r["slot"] for r in rows}),
        "zero_parent_actions": sum(r["parent_steps"] == 0 for r in rows),
        "nearest_mm": distribution([r["nearest_mm"] for r in rows if r["nearest_mm"] is not None]),
        "any_depth": sum(r["any_depth"] for r in rows),
        "any_transverse": sum(r["any_transverse"] for r in rows),
        "both_but_separate": sum(r["separate"] for r in rows),
        "neither": sum(not r["any_depth"] and not r["any_transverse"] for r in rows),
        "entered": len(inside),
        "entered_programs": len({r["slot"] for r in inside}),
        "entered_nearest_mm": distribution([r["nearest_mm"] for r in inside]),
        "aligned_gap_mm": distribution([r["aligned_gap_mm"] for r in inside]),
        "matched": compare(rows, "matched_nearest_mm"),
        "complete": compare(rows, "nearest_mm"),
    }


def derive(study, packets, out):
    cases, links = catalogue(study)
    require(set(packets) == cases.keys(), "geometry coverage")
    rows, distances = {}, {}
    for k, c in cases.items():
        record = original(c)
        require(packets[k]["original"] == logs.digest(record), "action record")
        ep = record["episode"]
        values, distances[k] = measurement(
            c.outcome, ep["milestones"], len(ep["actions"]), packets[k]
        )
        rows[k] = {
            "pair": c.pair,
            "slot": c.slot,
            "arm": c.arm,
            "index": c.index,
            "scene": c.scene,
            "outcome": c.outcome,
            **values,
        }
    _csv(out / "episodes.csv", list(rows.values()))
    pairs = [
        paired(a, b, rows, distances, changes.compare(original(cases[a]), original(cases[b])), kind)
        for a, b, kind in links
    ]
    _csv(out / "pairs.csv", pairs)
    result = {
        "assessment": study.receipts["test"],
        "recordings": len(cases),
        "actions": sum(r["steps"] for r in rows.values()),
        "outcomes": dict(Counter(r["outcome"] for r in rows.values())),
        "cleared": {},
    }
    for arm in p.ARMS:
        group = [r for r in pairs if r["arm"] == arm and r["role"] == "cleared"]
        result["cleared"][arm] = {
            "all": summary(group),
            "continued": summary([r for r in group if r["continuation"]]),
        }
    _json(out / "summary.json", result)
    return result


def build(study, cache=CACHE, output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new motion record directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "measured"
        folder.mkdir()
        name = "trajectories.json.xz"
        data = output if verify else cache
        proof = logs.read(data / "manifest.json")
        timer = logs.read(data / "timing.json")
        require(
            proof["assessment"] == study.receipts["test"]
            and not timer["running"]
            and proof["code"] == records.file_hash(Path(__file__))
            and proof["measurement"] == records.file_hash(p.PROJECT / "report/approach.py"),
            "geometry inputs",
        )
        if verify:
            require(proof["sha256"] == records.file_hash(data / name), "geometry packet hash")
            with lzma.open(data / name, "rt") as stream:
                packets = json.load(stream)
        else:
            packets = {f.stem: logs.read(f) for f in sorted((data / "episodes").glob("*.json"))}
            with lzma.open(folder / name, "xt", preset=3) as stream:
                json.dump(packets, stream, separators=(",", ":"), allow_nan=False)
            logs.write(
                folder / "manifest.json", {**proof, "sha256": records.file_hash(folder / name)}
            )
            logs.write(folder / "timing.json", timer)
        result = derive(study, packets, folder)
        if verify:
            for path in folder.iterdir():
                require(
                    path.read_bytes() == (output / path.name).read_bytes(),
                    "geometry table " + path.name,
                )
        else:
            folder.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    study = Study()
    if not args.verify:
        require(not args.output.exists(), "new geometry output")
        record(study, args.cache, args.workers)
    result = build(study, args.cache, args.output, verify=args.verify)
    print("Measurements checked for", result["recordings"], "trajectories")


if __name__ == "__main__":
    main()
