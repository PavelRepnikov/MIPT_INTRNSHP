"""Render and audit illustrative ToolHang search streams from fixed actions."""

import argparse
import hashlib
import tempfile
from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, sandbox
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts
from study import register

from . import evidence, peg_edits
from .check_main import require, rows

LIFTS = Path(__file__).resolve().parent / "results" / "tool-lifts"
RULES = LIFTS.parent.parent / "cues" / "CASES.md"
CASES = (
    ("closest", "minimum_gap_mm", min),
    ("longest", "longest_lift", max),
    ("brief", "longest_lift", min),
    ("small", "median_tip_error_mm", min),
    ("large", "median_tip_error_mm", max),
)


def choose(streams, assignments):
    selected = []
    for case, key, pick in CASES:
        number, row = pick(
            ((i, s) for i, s in enumerate(streams, 1) if s[key] != ""),
            key=lambda entry: float(entry[1][key]),
        )
        item = next(a for a in assignments if a["stream"] == row["stream"])
        require(row["scene"] == item["scene"], "example scene")
        selected.append(
            {
                "case": case,
                "stream": row["stream"],
                "number": number,
                "scene": int(row["scene"]),
                "first_lift": int(row["first_lift"]),
                "policy": item["policy"],
                "path": item["file"],
                "video": case + ".mp4",
                "source": case + ".py.txt",
            }
        )
    return selected


def selection():
    items = choose(rows(LIFTS / "streams.csv"), rows(LIFTS / "assignments.csv"))
    require([x["number"] for x in items] == [14, 57, 55, 25, 1], "published examples")
    return items


def verify_media(directory, item):
    video = directory / item["video"]
    source = (directory / item["source"]).read_bytes()
    require(
        sandbox.identifier(source) == item["policy"] and not evidence._PRIVATE.search(source),
        "clip source",
    )
    frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(video))
    require(
        frames == sim.HORIZONS[sim.TOOLHANG] + 1 and abs(frames / 20 - seconds) < 0.06,
        "clip duration",
    )
    return {**item, "frames": frames, "sha256": hashlib.sha256(video.read_bytes()).hexdigest()}


def verify(directory):
    index = logs.read(directory / "index.json")
    expected = selection()
    require(
        {f.name for f in directory.iterdir()}
        == {"index.json"} | {e[k] for e in expected for k in ("video", "source")},
        "clip inventory",
    )
    require(
        index["clips"] == [verify_media(directory, item) for item in expected], "clip integrity"
    )
    return index


def from_journal(directory, *, render=False):
    base = register.ROOT / "search" / sim.TOOLHANG
    viewer = (
        closing(MatchedStarts(sim.make_env(sim.TOOLHANG, False), base, replay=True))
        if render
        else nullcontext()
    )
    checks = []
    with viewer as env:
        for item in selection():
            path = register.ROOT / item["path"]
            require(path.resolve().is_relative_to(base.resolve()), "search stream path")
            data = logs.read(path)
            episode, meta = recording.read(path, expected_policy=item["policy"])
            key = logs.digest([peg_edits.stream_key(data), data["driver"], data["diagnosis"]])
            require(
                key == item["stream"]
                and episode.seed == item["scene"]
                and episode.milestones["frame_lifted"] == item["first_lift"]
                and len(episode.actions) == sim.HORIZONS[sim.TOOLHANG],
                "original stream",
            )
            source = sandbox.load_source(path.with_name("program.py"))
            require(
                sandbox.identifier(source) == item["policy"]
                and not evidence._PRIVATE.search(source),
                "program identity",
            )
            if render:
                recording.replay(env, episode, meta, directory / item["video"])
                with (directory / item["source"]).open("xb") as file:
                    file.write(source)
                print(item["case"], item["scene"], flush=True)
            checks.append(verify_media(directory, item))
    return {"rule_commit": register.publication(RULES), "clips": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    folder = args.directory
    register.verify(history=True, runtime=not args.verify)
    if args.verify:
        require(verify(folder) == from_journal(folder), "recorded clip evidence")
    else:
        if folder.exists():
            raise FileExistsError(folder)
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            work = Path(tmp) / "videos"
            work.mkdir()
            logs.write(work / "index.json", from_journal(work, render=True))
            verify(work)
            work.rename(folder)
    print("All five ToolHang examples checked.")


if __name__ == "__main__":
    main()
