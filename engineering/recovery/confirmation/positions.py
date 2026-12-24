"""Replay the 311 selected starts from fixed commands, without running a generated program."""

import argparse
import json
import lzma
import math
import multiprocessing as mp
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from experiments import records
from report.diagnostics import _json
from search import logs
from search.resets import MatchedStarts

from .. import collect, geometry, protocol
from ..protocol import require
from . import approach
from . import design as d
from .observations import Study

OUTPUT = d.HERE / "approach"
CACHE = d.ROOT.with_name(d.ID + "-approach")
_env = None


def identity(study):
    paths = [
        "recovery/geometry.py",
        "report/approach.py",
        "evaluator/recording.py",
        "recovery/confirmation/positions.py",
        "recovery/confirmation/APPROACH.md",
    ]
    return {
        "assessment": study.receipts["test"],
        "sources": {name: records.file_hash(protocol.PROJECT / name) for name in paths},
    }


def initialize():
    global _env
    _env = geometry.Tracking(
        MatchedStarts(sim.make_env(sim.PEG, False), d.ROOT / "test" / sim.PEG, replay=True)
    )


def original(row):
    path = d.ROOT / "test" / collect.key(d.SLOT, row["role"]) / f"{int(row['scene'])}.json"
    record = logs.read(path)
    ep = record["episode"]
    require(
        logs.digest(record) == row["record"]
        and record["policy"] == row["policy"]
        and ep["outcome"] == row["outcome"]
        and ep["seed"] == int(row["scene"])
        and ep["reset_sensor_hash"] == row["reset"]
        and ep["layout_hash"] == row["layout"],
        "fixed trajectory",
    )
    return path, ep


def playback(job):
    key, row, folder = job
    path, ep = original(row)
    episode, metadata = recording.read(path, expected_policy=row["policy"])
    recording.replay(_env, episode, metadata)
    trace = {
        **_env.trace,
        "original": row["record"],
        "entered": ep["milestones"].get("entered"),
    }
    geometry.measurement(episode.outcome, episode.milestones, len(episode.actions), trace)
    logs.write(folder / f"{key}.json", trace)
    return key


def record(study, selected, cache, workers):
    require(1 <= workers <= 8, "position worker count")
    manifest = {**identity(study), "workers": workers}
    folder = cache / "episodes"
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        proof = cache / "manifest.json"
        if not proof.exists():
            logs.write(proof, manifest)
        require(logs.read(proof) == manifest, "playback copy")
        jobs = [(k, v, folder) for k, v in selected.items() if not (folder / f"{k}.json").exists()]
        if not jobs:
            return
        with (
            records.ActiveTimer(cache) as timer,
            ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=initialize
            ) as pool,
        ):
            for i, key in enumerate(pool.map(playback, jobs), 1):
                require(jobs[i - 1][0] == key, "case playback order")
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


def verify(study, output=OUTPUT):
    result = approach.verify(directory=output)
    selected = approach.select()
    manifest = logs.read(output / "manifest.json")
    workers = manifest.pop("workers")
    require(
        1 <= workers <= 8
        and not manifest.pop("timing")["running"]
        and manifest.pop("summary") == records.file_hash(output / "summary.json")
        and manifest == identity(study),
        "case playback proof",
    )
    with lzma.open(output / "coordinates.json.xz") as stream:
        packets = json.load(stream)
    for key, row in selected.items():
        _, ep = original(row)
        values, _ = geometry.measurement(
            ep["outcome"], ep["milestones"], len(ep["actions"]), packets[key]
        )
        observed = approach.measure(row, packets[key])
        require(
            all(
                observed[k] == values[k]
                for k in ("entered", "any_depth", "any_transverse", "separate", "nearest_step")
            )
            and math.isclose(observed["nearest_mm"], values["nearest_mm"], abs_tol=1e-9, rel_tol=0),
            "independent case measurement",
        )
    return result


def build(study, cache=CACHE, output=OUTPUT, workers=4):
    if output.exists() or output.is_symlink():
        raise FileExistsError("Use a new position output directory")
    selected = approach.select()
    record(study, selected, cache, workers)
    packets = {f.stem: logs.read(f) for f in sorted((cache / "episodes").glob("*.json"))}
    rows, result = approach.derive(selected, packets)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        file = folder / "coordinates.json.xz"
        with lzma.open(file, "xt", preset=3) as stream:
            json.dump(packets, stream, allow_nan=False, separators=(",", ":"))
        _json(folder / "summary.json", {**result, "coordinates_sha256": records.file_hash(file)})
        (folder / "episodes.csv").write_bytes(approach.table(rows))
        logs.write(
            folder / "manifest.json",
            {
                **logs.read(cache / "manifest.json"),
                "timing": logs.read(cache / "timing.json"),
                "summary": records.file_hash(folder / "summary.json"),
            },
        )
        verify(study, folder)
        folder.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.verify:
        result = verify(Study(), args.output)
    else:
        result = build(Study(), args.cache, args.output, args.workers)
    print("Measurements checked for", result["recordings"], "trajectories")
