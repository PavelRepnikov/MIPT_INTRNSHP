"""Replay the first registered examples. Keep one raw clip per distinct execution."""

import argparse
import subprocess
import tempfile
from contextlib import closing, nullcontext
from pathlib import Path
from types import SimpleNamespace

import imageio_ffmpeg

from evaluator import simulator as sim
from experiments import records
from recovery import movies, panels
from search import logs
from search.resets import MatchedStarts

from . import check, planning
from .case import design as case
from .evidence import STUDIES
from .observations import Study
from .scoring import GAP, require, stratum

RATE = movies.RATE
COLUMNS = {
    "parent": ("Original", "d3e2ec"),
    "open": ("Open", "ffca86"),
    "guard": ("Guarded", "79e0ca"),
    "focused": ("Focused", "79e0ca"),
}
TAGS = {
    "both": "Default and square fits present",
    "default": "Default fit only",
    "square": "Square fit only",
    "neither": "Neither fit present",
}


def addresses(examples, fixed):
    unique = {}
    for reason, ref in examples.items():
        if ref is not None:
            slot, index = (case.SLOT, ref) if fixed else ref
            unique.setdefault((slot, index), []).append(reason)
    return [{"slot": s, "index": i, "categories": v} for (s, i), v in unique.items()]


def caption(text, x, y, size, colour, *, when=None):
    spec = (
        f"drawtext=font=DejaVu Sans:text='{text}':x={x}:y={y}:fontsize={size}:fontcolor=0x{colour}"
    )
    return spec + (f":enable='{when}'" if when else "")


def tile(number, role, name, item, total):
    """Show reset, exactly one frame per command, then visibly labeled end holds."""
    title, accent = COLUMNS[role]
    status, colour = movies.label({**item, "fault": item["fault"] or {}})
    steps = item["steps"]
    note = "Kept original" if name == "parent" and role != "parent" else ""
    if role == "guard":
        note = "Same edit behind the guard"
    elif role == "open" and name != "parent":
        note = "Edit on every start"
    elif role == "focused" and name != "parent":
        note = "Edit on missing targets"
    elif role == "parent":
        note = "Unmodified"
    suffix = "command" if steps == 1 else "commands"
    line = [
        f"[{number}:v]setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={total - steps - 1}",
        "scale=624:416:flags=lanczos,pad=640:574:8:84:0x102433",
        caption(title, 16, 27, 34, accent),
        caption(note, "w-text_w-16", 35, 21, "e0ebf2"),
        caption("Commands  %{n}", 16, 523, 25, "f4f8fc", when=f"lt(n,{steps})"),
        caption(status, 16, 523, 22 if len(status) > 25 else 25, colour, when=f"gte(n,{steps})"),
        caption(
            f"{steps} {suffix}  ·  Hold", "w-text_w-16", 526, 20, "dae8ee", when=f"gt(n,{steps})"
        ),
    ]
    return ",".join(line) + f"[side{number}]"


def align(folder, name, record, items, render):
    roles = ("parent", "open", "guard" if "guard" in items else "focused")
    total = max(items[r]["steps"] for r in roles) + 1 + RATE
    if render:
        args = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-filter_complex_threads", "1"]
        filters = []
        for i, k in enumerate(roles):
            args += ["-i", items[k]["file"]]
            filters.append(tile(i, k, record["sources"][k], items[k], total))
        label = (
            f"Program {record['slot']}   /   Layout {record['index']}   /   Scene {record['scene']}"
        )
        filters.append(
            ",".join(
                [
                    "[side0][side1][side2]hstack=inputs=3:shortest=1,pad=1920:640:0:66:0x071621",
                    caption(label, 16, 20, 24, "f4f8fc"),
                    caption(TAGS[record["stratum"]], "w-text_w-16", 20, 24, "b8d6e5"),
                ]
            )
        )
        subprocess.run(
            [
                *args,
                "-filter_complex",
                ";".join(filters),
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-crf",
                "16",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                name,
            ],
            cwd=folder,
            check=True,
        )
    require(imageio_ffmpeg.count_frames_and_secs(str(folder / name))[0] == total, "synchronization")
    return {
        "file": name,
        "roles": list(roles),
        "fps": RATE,
        "frames": total,
        "end_hold": RATE,
        "sha256": records.file_hash(folder / name),
    }


def describe(study, examples, folder, render):
    fixed = study.design is case
    picks = addresses(examples, fixed)
    roles = case.ROLES if fixed else planning.LABELS
    clips = []
    playback = (
        closing(
            MatchedStarts(sim.make_env(sim.PEG, False), study.root / "test" / sim.PEG, replay=True)
        )
        if render and picks
        else nullcontext()
    )
    with playback as env:
        for location in picks:
            s, i = location["slot"], location["index"]
            group = next(g for g in study.groups if g["slot"] == s)
            series = study.deployed(group)

            def lookup(stage, slot, name, actual=s, mapping=series):
                require(stage == "test" and slot == actual, "example binding")
                return mapping[name]

            view = SimpleNamespace(series=lookup)
            scene = study.scenes[i - 1]
            flags = panels.frame(study.root / "test" / sim.PEG / "starts" / f"{scene}.bin")[
                "available"
            ]
            record = {
                **location,
                "scene": scene,
                "stratum": stratum(flags["target"], flags["square"]),
                "sources": group["sources"],
                "before": series["parent"].outcomes[i - 1],
            }
            items, used = {}, {}
            base = f"{s:04}-{i:04}"
            for role in roles:
                seq = series[role]
                if seq.outcomes[i - 1] == GAP:
                    continue
                if seq.policy not in used:
                    pick = {**record, "proposed": seq.outcomes[i - 1]}
                    used[seq.policy] = movies.clip(view, pick, role, base + "-" + role, env, folder)
                items[role] = used[seq.policy]
            grid = align(folder, base + ".mp4", record, items, render)
            clips.append(
                {
                    **record,
                    "programs": items,
                    "playbacks": len(used),
                    "actions": sum(t["steps"] for t in used.values()),
                    "grid": grid,
                }
            )
    return {"receipt": study.receipts["test"], "examples": examples, "clips": clips}


def verify(study, examples, folder):
    index = logs.read(folder / "index.json")
    require(index == describe(study, examples, folder, False), "movie bindings")
    expected = {"index.json"}
    for row in index["clips"]:
        expected.add(row["grid"]["file"])
        for item in row["programs"].values():
            expected.update([item["file"], item["program"]])
    require(expected == {p.name for p in folder.iterdir()}, "video set")
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    d = STUDIES[args.study]
    study = Study(d)
    examples = check.verify(d.HERE)["results"]["examples"]
    folder = d.HERE / "videos"
    if not args.verify:
        require(not folder.exists() and not folder.is_symlink(), "new recordings")
        with tempfile.TemporaryDirectory(dir=d.HERE) as tmp:
            out = Path(tmp) / "videos"
            out.mkdir()
            logs.write(out / "index.json", describe(study, examples, out, True))
            verify(study, examples, out)
            out.rename(folder)
    report = verify(study, examples, folder)
    print("Categories", examples)
    print(
        "Distinct examples",
        len(report["clips"]),
        "playbacks",
        sum(r["playbacks"] for r in report["clips"]),
    )


if __name__ == "__main__":
    main()
