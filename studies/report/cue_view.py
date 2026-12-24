"""Join the recorded ToolHang motion measurements, films and public signal comparison."""

import argparse
import json
import lzma
from collections import Counter
from pathlib import Path

from evaluator import simulator as sim

from . import check_cues, cue_cases, standalone, tool_lifts
from .check_main import require, rows

TEMPLATE = Path(__file__).with_name("cues.html")


def intervals(flags):
    runs = []
    for t, value in enumerate(flags):
        if not value:
            continue
        if not runs or runs[-1][1] + 1 != t:
            runs.append([t, t])
        else:
            runs[-1][1] = t
    return runs


def trace(measured, observed):
    points = [dict(zip(tool_lifts.FIELDS, x, strict=True)) for x in measured["samples"]]
    require(
        [t for t, x in enumerate(points) if x["lift"]] == observed["positive"]
        and [t for t, x in enumerate(points) if x["tip_error_mm"] is not None]
        == [x[0] for x in observed["checks"]]
        and observed["diagnosis"] == measured["diagnosis"],
        "same observer and native ticks across two independent action replays",
    )
    return {
        "actions": len(points) - 1,
        "tracks": {
            k: intervals(p[k] for p in points) for k in ("lift", "grip", "confirmed", "has_rim")
        },
        "samples": {
            k: [[t, round(p[k], 3)] for t, p in enumerate(points) if p[k] is not None]
            for k in ("gap_mm", "tip_error_mm", "rim_error_mm")
        },
        "cues": check_cues.first_signals(observed),
    }


def trajectories(root, clips):
    folder = root / "results" / "tool-lifts"
    entries = rows(folder / "streams.csv")
    video = {clip["stream"]: clip for clip in clips}
    occurrence = {}
    for item in rows(folder / "assignments.csv"):
        occurrence.setdefault(item["stream"], item)
    with lzma.open(folder / "samples.json.xz", "rt") as source:
        values = json.load(source)
    with lzma.open(root / "cues" / "search" / "samples.json.xz", "rt") as source:
        cues = json.load(source)["samples"]
    require(
        list(values) == [r["stream"] for r in entries] == list(occurrence)
        and set(values) == {k for k, v in cues.items() if v["positive"]}
        and set(video).issubset(values),
        "lifted streams and illustrative films",
    )
    result = []
    for i, row in enumerate(entries, 1):
        key = row["stream"]
        source = occurrence[key]
        clip = video.get(key)
        if clip is not None:
            require(
                clip["number"] == i
                and clip["path"] == source["file"]
                and clip["policy"] == source["policy"],
                "example stream",
            )
        meta = {
            "diagnosis": values[key]["diagnosis"],
            "episode": {
                "actions": [None] * sim.HORIZONS[sim.TOOLHANG],
                "seed": int(row["scene"]),
                "milestones": {"frame_lifted": int(row["first_lift"])},
            },
        }
        check = tool_lifts.describe(meta, values[key])
        require(
            all(row[k] == ("" if v is None else str(v)) for k, v in check.items()),
            "lifted trajectory summary",
        )
        path = Path(source["file"])
        result.append(
            {
                **trace(values[key], cues[key]),
                "number": i,
                "video": clip,
                "stream": key,
                "scene": int(row["scene"]),
                "policy": source["policy"],
                "records": int(row["records"]),
                "job": "/".join(path.parts[1:4]),
                "slot": int(path.parts[5]),
                "first": check["first_lift"],
                "longest": check["longest_lift"],
                "closest": round(check["minimum_gap_mm"], 3),
            }
        )
    return result


def program_detections(programs, episodes):
    """Count outcome and motion cue coincidences once per distinct source and reset."""
    lifts = Counter()
    detected = Counter()
    seen = set()
    for episode in episodes:
        key = (episode["policy"], episode["scene"])
        require(key not in seen, "a single execution per source and reset")
        seen.add(key)
        if episode["frame"] == "True":
            lifts[key[0]] += 1
            if episode["tentative"] != "":
                detected[key[0]] += 1
    require({p["policy"] for p in programs} == {p for p, _ in seen}, "cue panel sources")
    result = []
    for program in programs:
        key = program["policy"]
        require(lifts[key] == int(program["lift"]), "matched frame lifts")
        result.append({**program, "detected": detected[key]})
    return result


def assemble(root):
    folder = root / "cues"
    original, new, info = check_cues.verify(root)
    clips = cue_cases.verify(folder / "videos")["clips"]
    items = trajectories(root, clips)
    return {
        "traces": items,
        "examples": [x["number"] for x in clips],
        "accuracy": {"search": original, "panel": new},
        "leaders": rows(folder / "results" / "leaders.csv"),
        "programs": program_detections(
            rows(folder / "results" / "programs.csv"), rows(folder / "results" / "episodes.csv")
        ),
        "summary": info["leaders"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=TEMPLATE.parent)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = assemble(args.root)
    page = standalone.page(TEMPLATE.read_text(), data)
    target = args.root / "cues" / "index.html"
    if args.verify:
        require(page == target.read_text(), "published observational timelines")
    else:
        with target.open("x") as f:
            f.write(page)
    print(
        "Verified", len(data["traces"]), "timelines,", len(data["leaders"]), "leader pairs", target
    )


if __name__ == "__main__":
    main()
