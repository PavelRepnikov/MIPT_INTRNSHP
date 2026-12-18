"""Audit the fixed case, the smaller discovery panel and the synchronized recordings."""

import re

import imageio_ffmpeg

from experiments import records
from search import logs

from .. import replay as engine
from .. import verification
from ..protocol import require
from ..subsets.observations import Study as PhaseStudy
from . import (
    approach,
    check,
    evidence,
    example,
    export,
    movies,
    positions,
    replay,
    run,
    sensors,
    trajectories,
)
from . import design as d
from .observations import Study

REVIEW = (
    "check.py",
    "registration.json",
    "assessment.json",
    "PLAN.md",
    "results/episodes.csv.xz",
    "results/summary.json",
    "replication/summary.json",
    "example/episodes.csv",
    "example/summary.json",
    "sensors/summary.json",
    "sensors/discovery.csv",
    "sensors/replication.csv",
    "approach.py",
    "approach/coordinates.json.xz",
    "approach/episodes.csv",
    "approach/manifest.json",
    "approach/summary.json",
    "trajectories.py",
    trajectories.PACK,
    "videos/index.json",
    *(f"programs/{k}.py.txt" for k in d.ROLES),
)


def recordings(root=d.HERE):
    clips = logs.read(root / "videos" / "index.json")["clips"]
    names = []
    for item in clips:
        name = item["grid"]["file"]
        require(
            re.fullmatch(r"(?:discovery|replication)-[0-9]{4}\.mp4", name)
            and name == f"{item['panel']}-{item['index']:04d}.mp4"
            and name not in names,
            "case clip",
        )
        names.append(name)
    return names


def verify_repeats(result):
    return verification.verify_repeats(result, d, replay)


def verify(*, full=False):
    example.verify()
    result = check.verify()
    verify_repeats(result)
    items = logs.read(movies.DIRECTORY / "index.json")["clips"]
    for row, name in zip(items, recordings(), strict=True):
        file = movies.DIRECTORY / name
        require(
            records.file_hash(file) == row["grid"]["sha256"]
            and imageio_ffmpeg.count_frames_and_secs(str(file))[0] == row["grid"]["frames"],
            "case video digest and frame count",
        )
    if full:
        if d.ROOT.exists():
            evidence.verify(against=d.ROOT)
        else:
            evidence.restore()
        print("Case archives verified", flush=True)
        run.run(audit=True)
        study = Study()
        require(
            logs.read(replay.OUTPUT / "manifest.json")
            == {**engine.manifest(study, replay.SCHEDULE), "workers": 4},
            "case replay sources",
        )
        example.build(PhaseStudy(), verify_only=True)
        export.build(study, verify=True)
        replay.verify(study)
        movies.verify()
        positions.verify(study)
    else:
        approach.verify()
    trajectories.verify(journal=d.ROOT if full else None)
    sensors.verify(frames=full)
    print("Verified", d.ID, flush=True)
