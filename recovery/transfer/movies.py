"""Illustrate the observed transfer on one retained insertion and one cleared exception."""

import argparse
import tempfile
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path
from types import SimpleNamespace

import imageio_ffmpeg

from evaluator import simulator as sim
from experiments import records
from search import logs
from search.resets import MatchedStarts

from .. import movies, panels
from ..protocol import require
from . import check, motion
from . import design as d
from .observations import Study

DIRECTORY = d.HERE / "videos"
HEADINGS = (("Original program", "Main study"), ("Perception transfer", "Context · Draft 54"))
NAMES = ("kept", "fallback")
SOURCES = ("0001-parent.py.txt", "0001-context.py.txt")


def classify(flags):
    return "default" if flags["target"] else "square_only" if flags["square"] else "neither"


def pick(before, after, strata):
    selected = {}
    for i, (base, changed, group) in enumerate(zip(before, after, strata, strict=True), 1):
        if base == changed == check.WIN:
            selected.setdefault("kept", i)
        if base in check.ERRORS and changed in check.KNOWN - check.ERRORS and group == "neither":
            selected.setdefault("fallback", i)
    require(set(selected) == set(NAMES), "transfer examples")
    return selected


def cameras(study, programs):
    strata = []
    for seed in study.data["test"]["scenes"]:
        file = study.root / "test" / sim.PEG / "starts" / (str(seed) + ".bin")
        frame = panels.frame(file)
        for series in programs.values():
            record = logs.read(series.folder / (str(seed) + ".json"))
            require(record["episode"]["reset_sensor_hash"] == frame["sensor"], "transfer camera")
        strata.append(classify(frame["available"]))
    counts = {}
    for role, series in programs.items():
        by_group = {label: Counter() for label in ("default", "square_only", "neither")}
        for label, outcome in zip(strata, series.outcomes, strict=True):
            by_group[label][outcome] += 1
        counts[role] = by_group
    return strata, counts


def describe(study, folder, render):
    decision = study.pairs[1]
    require(
        decision["study"] == "main"
        and any(
            item["arm"] == "context"
            and item["priority"] == decision["selected"]["context"]
            and item["draft"] == 54
            and item["function"] == "perceive"
            for item in decision["rows"]
        ),
        "selected transfer",
    )
    programs = {
        key: study.series("test", 1, study.deployment(1, label))
        for key, label in (("parent", "recipient"), ("context", "context"), ("ordinary", "usual"))
    }

    def series(stage, slot, role):
        require((stage, slot) == ("test", 1), "example address")
        return programs[role]

    view = SimpleNamespace(series=series)
    groups, totals = cameras(study, programs)
    a, b = programs["parent"], programs["context"]
    selected = pick(a.outcomes, b.outcomes, groups)
    playback = (
        closing(
            MatchedStarts(sim.make_env(sim.PEG, False), study.root / "test" / sim.PEG, replay=True)
        )
        if render
        else nullcontext()
    )
    clips = []
    with playback as env:
        for name in NAMES:
            i = selected[name] - 1
            item = {
                "slot": 1,
                "index": i + 1,
                "scene": a.scenes[i],
                "before": a.outcomes[i],
                "proposed": b.outcomes[i],
                "available": groups[i],
                "name": name,
            }
            parts = [
                movies.clip(view, item, role, name, env, folder) for role in ("parent", "context")
            ]
            pair = movies.align(folder, name + ".mp4", item, parts, render, headings=HEADINGS)
            clips.append({**item, "parent": parts[0], "context": parts[1], "paired": pair})
    return {
        "receipt": study.receipts["test"],
        "clips": clips,
        "openings": totals,
        "motions": motion.audit(study),
    }


def verify(directory=DIRECTORY, *, study=None):
    data = logs.read(directory / "index.json")
    require(data["receipt"] == logs.digest(logs.read(d.RECEIPTS[-1])), "transfer clip receipt")
    if study is not None:
        require(data == describe(study, directory, False), "transfer recordings")
    names = {"index.json", *SOURCES}
    for clip, label in zip(data["clips"], NAMES, strict=True):
        for role, suffix in (("parent", "-parent"), ("context", "-revision"), ("paired", "")):
            item = clip[role]
            name = label + suffix + ".mp4"
            names.add(name)
            frames = item["frames"] if role == "paired" else 1 + item["steps"]
            require(
                item["file"] == name
                and records.file_hash(directory / name) == item["sha256"]
                and imageio_ffmpeg.count_frames_and_secs(str(directory / name))[0] == frames,
                "transfer clip metadata",
            )
            if role != "paired":
                source = f"0001-{role}.py.txt"
                require(
                    item["program"] == source
                    and "candidate:" + records.file_hash(directory / source) == item["policy"],
                    "transfer source",
                )
    require(names == {p.name for p in directory.iterdir()}, "transfer video set")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    study = Study()
    if not args.verify:
        require(not DIRECTORY.exists(), "new transfer recordings")
        with tempfile.TemporaryDirectory(dir=d.HERE) as tmp:
            out = Path(tmp) / "clips"
            out.mkdir()
            logs.write(out / "index.json", describe(study, out, True))
            verify(out)
            out.rename(DIRECTORY)
    for clip in verify(study=study)["clips"]:
        print(clip["name"], clip["index"], clip["scene"])
