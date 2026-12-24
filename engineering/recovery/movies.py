"""Replay selected held-out commands and align two verified clips by control step."""

import argparse
import json
import subprocess
import tempfile
from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, sandbox
from evaluator import simulator as sim
from experiments import records
from report.evidence import _PRIVATE
from search import logs
from search.resets import MatchedStarts

from . import changes, check
from . import protocol as p
from .observations import Study
from .protocol import require

DIRECTORY = p.HERE / "videos"
TITLES = {"masked": "Masked error", "usual": "Ordinary feedback", "context": "Added context"}
LIMIT = 100
RATE = 20


def clip(study, example, arm, base, env, dest, *, source_file=None):
    slot = example["slot"]
    series = study.series("test", slot, arm)
    scene = example["scene"]
    number = example["index"] - 1
    source = sandbox.load_source(series.program)
    require(
        series.scenes[number] == scene
        and sandbox.identifier(source) == series.policy
        and not _PRIVATE.search(source),
        "example source",
    )
    path = series.folder / f"{scene}.json"
    record = logs.read(path)
    ep, meta = recording.read(path, expected_policy=series.policy)
    expected = example["before" if arm == "parent" else "proposed"]
    require(
        ep.seed == scene
        and ep.outcome == expected == series.outcomes[number]
        and ep.limit == LIMIT
        and meta["settings"]["sim_config"]["control_freq"] == RATE,
        "example scene",
    )
    name = base + ("-parent" if arm == "parent" else "-revision") + ".mp4"
    raw = source_file or dest / f"{slot:04}-{arm}.py.txt"
    if env:
        recording.replay(env, ep, meta, dest / name)
        if source_file is None and not raw.exists():
            with raw.open("xb") as f:
                f.write(source)
    require(
        raw.read_bytes() == source
        and imageio_ffmpeg.count_frames_and_secs(str(dest / name))[0] == 1 + len(ep.actions),
        "clip length or source",
    )
    return {
        "file": name,
        "program": raw.name,
        "policy": series.policy,
        "steps": len(ep.actions),
        "outcome": ep.outcome,
        "fault": record["fault"],
        "milestones": ep.milestones,
        "record": logs.digest(record),
        "trace": logs.digest([ep.reset_sensor_hash, ep.actions, ep.state_hashes]),
        "sha256": records.file_hash(dest / name),
    }


def label(item):
    result = item["outcome"]
    fault = item["fault"]
    if result == "success":
        return "Inserted", "8eefd2"
    if result in check.ERRORS:
        error = fault.get("exception")
        line = fault.get("line")
        desc = {
            "invalid_action": "Invalid command",
            "policy_timeout": "Time limit in policy",
            "policy_error": "Policy exception",
        }[result]
        if error in check.EXCEPTIONS and type(line) is int:
            desc = f"{error} on line {line}"
        return desc, "ffad82"
    require(result in ("terminated", "step_limit", "truncated"), "complete example")
    return "No insertion", "dbe8f9"


def align(folder, name, example, items, render, *, headings=None):
    """Align the original clips at reset. Clearly mark the display-only end holds."""
    require(
        len(items) == 2
        if headings is None
        else len(headings) == len(items) and len(items) in (2, 4),
        "two-program comparison or fixed four-program case",
    )
    total = max(c["steps"] for c in items) + 1 + RATE
    if render:
        args = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-filter_complex_threads", "1"]
        filters = []
        for i, item in enumerate(items):
            args += ["-i", item["file"]]
            steps = item["steps"]
            pad = total - steps - 1
            if headings is not None:
                title, extra = headings[i]
            else:
                title = "Parent program" if i == 0 else TITLES[example["arm"]] + " revision"
                extra = (
                    f"Slot {example['slot']:04}"
                    if i == 0
                    else ("Adopted" if example["gate"] == "adopt" else "Rejected proposal")
                )
            status, color = label(item)
            count = "1 command" if steps == 1 else f"{steps} commands"
            draw = "drawtext=font=DejaVu Sans"
            filters.append(
                f"[{i}:v]setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={pad},"
                "pad=w=iw:h=ih+112:x=0:y=56:color=0x10232e,"
                f"{draw}:text='{title}':fontsize=26:x=18:y=15:fontcolor=white,"
                f"{draw}:text='{extra}':fontsize=20:x=w-text_w-20:y=18:fontcolor=0xb6d5e0,"
                f"{draw}:text='Commands %{{n}}':fontsize=22:x=18:y=h-38:fontcolor=white"
                f":enable='lt(n,{steps})',"
                f"{draw}:text='{status} after {count}':fontsize=22:x=18:y=h-38"
                f":fontcolor=0x{color}:enable='gte(n,{steps})',"
                f"{draw}:text='Final frame held':fontsize=18:x=w-text_w-20:y=h-36"
                f":fontcolor=0xb6d5e0:enable='gt(n,{steps})'[side{i}]"
            )
        if len(items) == 2:
            filters.append("[side0][side1]hstack=inputs=2:shortest=1")
        else:
            filters.extend(
                (
                    "[side0][side1]hstack=inputs=2:shortest=1[top]",
                    "[side2][side3]hstack=inputs=2:shortest=1[bottom]",
                    "[top][bottom]vstack=inputs=2:shortest=1",
                )
            )
        args += [
            "-filter_complex",
            ";".join(filters),
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            name,
        ]
        subprocess.run(args, cwd=folder, check=True)
    require(imageio_ffmpeg.count_frames_and_secs(str(folder / name))[0] == total, "paired video")
    return {
        "file": name,
        "sha256": records.file_hash(folder / name),
        "frames": total,
        "end_hold": RATE,
        "fps": RATE,
    }


def describe(study, results, dest, render):
    tables, summary, _, _ = check.files(results)
    require(summary["receipts"] == study.receipts, "assessment receipts")
    # Recover numeric ordering directly from the comparison table.
    rows = [
        {**r, **{k: int(r[k]) for k in ("pair", "slot", "index", "scene")}}
        for r in tables["changes"]
    ]
    require(changes.examples(rows) == summary["examples"], "selection order")
    examples = summary["examples"]["selected"]
    viewer = (
        closing(
            MatchedStarts(sim.make_env(sim.PEG, False), study.root / "test" / sim.PEG, replay=True)
        )
        if render and examples
        else nullcontext()
    )
    clips = []
    with viewer as env:
        for i, pick in enumerate(examples, 1):
            base = f"{i:02}-{pick['arm']}"
            parent = clip(study, pick, "parent", base, env, dest)
            revision = clip(study, pick, pick["arm"], base, env, dest)
            synced = align(dest, base + ".mp4", pick, [parent, revision], render)
            clips.append({**pick, "parent": parent, "revision": revision, "paired": synced})
    return {
        "assessment": study.receipts["test"],
        "clips": clips,
        "absent": summary["examples"]["absent"],
    }


def verify(study, results=p.HERE / "results", output=DIRECTORY):
    data = logs.read(output / "index.json")
    require(data == describe(study, results, output, False), "video index")
    expected = {"index.json"}
    for c in data["clips"]:
        expected.add(c["paired"]["file"])
        for side in ("parent", "revision"):
            expected.update([c[side]["file"], c[side]["program"]])
    require({path.name for path in output.iterdir()} == expected, "video files")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    study = Study()
    results = p.HERE / "results"
    if not args.verify:
        if DIRECTORY.exists():
            raise FileExistsError("Use --verify to check the published videos")
        with tempfile.TemporaryDirectory(dir=DIRECTORY.parent) as tmp:
            out = Path(tmp) / "clips"
            out.mkdir()
            logs.write(out / "index.json", describe(study, results, out, True))
            verify(study, results, out)
            out.rename(DIRECTORY)
    index = verify(study, results)
    print(json.dumps({c["paired"]["file"]: c["reasons"] for c in index["clips"]}, indent=2))


if __name__ == "__main__":
    main()
