"""Replay stored commands to measure progress, entirely outside the evaluation budget."""

import argparse
import json
import lzma
import multiprocessing as mp
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from experiments import records
from recovery import geometry
from recovery.collect import key
from report.diagnostics import _json
from search import logs
from search.resets import MatchedStarts

from . import check, trajectory
from .evidence import STUDIES
from .scoring import require

_environment = None


def identity(d):
    sources = (
        "guard/DIAGNOSTICS.md",
        "guard/positions.py",
        "guard/trajectory.py",
        "guard/details.py",
        "recovery/geometry.py",
        "recovery/confirmation/approach.py",
        "report/approach.py",
        "evaluator/recording.py",
        "search/resets.py",
    )
    return {
        "assessment": logs.digest(logs.read(d.RECEIPTS[-1])),
        "sources": {k: records.file_hash(trajectory.HERE.parent / k) for k in sources},
        "workers": 4,
    }


def initialize(root):
    global _environment
    require(_environment is None, "new playback worker")
    _environment = geometry.Tracking(
        MatchedStarts(sim.make_env(sim.PEG, False), root / "test" / sim.PEG, replay=True)
    )


def playback(job):
    name, row, root, folder = job
    path = root / "test" / key(row["slot"], row["role"]) / f"{row['scene']}.json"
    packet = logs.read(path)
    require(logs.digest(packet) == row["record"], "bound playback")
    episode, metadata = recording.read(path, expected_policy=row["policy"])
    recording.replay(_environment, episode, metadata)
    trace = {
        **_environment.trace,
        "original": row["record"],
        "entered": episode.milestones.get("entered"),
    }
    geometry.measurement(episode.outcome, episode.milestones, len(episode.actions), trace)
    logs.write(folder / (name + ".json"), trace)
    return name


def capture(d, selected, cache):
    proof = identity(d)
    folder = cache / "episodes"
    folder.mkdir(exist_ok=True, parents=True)
    with logs.locked(cache):
        manifest = cache / "manifest.json"
        if not manifest.exists():
            logs.write(manifest, proof)
        require(logs.read(manifest) == proof, "playback sources")
        jobs = [
            (k, v, d.ROOT, folder)
            for k, v in selected.items()
            if not (folder / (k + ".json")).exists()
        ]
        if jobs:
            with (
                records.ActiveTimer(cache) as timer,
                ProcessPoolExecutor(
                    max_workers=proof["workers"],
                    mp_context=mp.get_context("spawn"),
                    initializer=initialize,
                    initargs=(d.ROOT,),
                ) as workers,
            ):
                for i, name in enumerate(workers.map(playback, jobs), 1):
                    require(name == jobs[i - 1][0], "measurement order")
                    if i % 100 == 0 or i == len(jobs):
                        timer.checkpoint()
                        print(
                            "Trajectory",
                            i,
                            "of",
                            len(jobs),
                            round(timer.active_s, 1),
                            "seconds",
                            flush=True,
                        )
        return {f.stem: logs.read(f) for f in sorted(folder.glob("*.json"))}


def save(d, folder):
    require(not folder.exists() and not folder.is_symlink(), "new position analysis")
    selected = trajectory.catalogue(d.HERE)
    cache = d.ROOT.with_name(d.ID + "-approach")
    packets = capture(d, selected[0], cache)
    rows, summary = trajectory.derive(selected, packets)
    with tempfile.TemporaryDirectory(dir=d.HERE) as tmp:
        out = Path(tmp) / "data"
        out.mkdir()
        locations = out / "coordinates.json.xz"
        with lzma.open(locations, "xt", preset=3) as file:
            json.dump(packets, file, separators=(",", ":"), allow_nan=False)
        with lzma.open(out / "episodes.csv.xz", "xb", preset=3) as file:
            file.write(trajectory.table(rows))
        _json(out / "summary.json", {**summary, "coordinates_sha256": records.file_hash(locations)})
        timing = (
            logs.read(cache / "timing.json")
            if packets
            else {"active_s": 0.0, "running": False, "partial": False}
        )
        logs.write(
            out / "manifest.json",
            {
                **identity(d),
                "timing": timing,
                "summary": records.file_hash(out / "summary.json"),
            },
        )
        trajectory.verify(d.HERE, out)
        out.rename(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    d = STUDIES[args.study]
    check.verify(d.HERE)
    folder = d.HERE / "approach"
    if not args.verify:
        save(d, folder)
    manifest = logs.read(folder / "manifest.json")
    require(all(manifest[k] == v for k, v in identity(d).items()), "geometry identity")
    result = trajectory.verify(d.HERE)
    print("Recordings", result["recordings"], "commands", result["commands"])


if __name__ == "__main__":
    main()
