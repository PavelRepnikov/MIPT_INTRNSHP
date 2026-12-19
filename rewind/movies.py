"""Representative replays from a new simulation of the exact recorded actions."""

import argparse
import tempfile
from contextlib import closing
from hashlib import sha256
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, rollout
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from . import design as d
from . import run

OUT = d.HERE / "videos"


def examples(data):
    """First selected win and miss as specified, plus a few named diagnostics."""
    cases = sorted(data["cases"], key=lambda r: (r["parent"], r["scene"]))
    choices = [
        ("First win by the selected move", lambda r: r["selected"]),
        ("First miss by the selected move", lambda r: not r["selected"]),
        ("A different draw succeeds", lambda r: not r["selected"] and r["draw_wins"]),
        (
            "Both simple movements miss",
            lambda r: r["draw_wins"] and not r["straight"] and not r["center"],
        ),
        ("All 32 movements miss", lambda r: not r["rescued"]),
    ]
    used = set()
    for title, predicate in choices:
        example = next((r for r in cases if predicate(r)), None)
        if example is None:
            continue
        p, s = example["parent"], example["scene"]
        if (p, s) in used:
            continue
        used.add((p, s))
        moves = [-1, data["selected"], 0, 1]
        first = next((m for m in example["winners"] if m >= 2), None)
        if first is not None and first not in moves:
            moves.append(first)
        yield {
            "title": title,
            "parent": p,
            "scene": s,
            "trigger": example["trigger"],
            "moves": moves,
        }


def describe(root, folder, env=None):
    """Rendering checks every state in addition to the checks in run.verify_stage."""
    receipt = logs.read(d.RECEIPTS["search"])
    items = list(examples(receipt["data"]))
    names = set()
    for row in items:
        p, s = row["parent"], row["scene"]
        base = logs.read(run.raw(root, "screen", p, s, -2))["result"]
        settings = base["simulator"]
        row["fps"] = settings["control_hz"]
        row["clips"] = []
        for m in row["moves"]:
            name = f"p{p:02}-{s}-" + ("original" if m == -1 else f"move{m:02}") + ".mp4"
            names.add(name)
            clip = folder / name
            result = logs.read(run.raw(root, "search", p, s, m))["result"]
            episode = rollout.Episode(**result["episode"])
            if env is not None:
                print("Rendering", name, flush=True)
                recording.replay(env, episode, settings, clip)
            frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(clip))
            d.require(
                frames == len(episode.actions) + 1 and abs(frames / row["fps"] - seconds) < 0.02,
                "video clock",
            )
            row["clips"].append(
                {
                    "file": name,
                    "move": m,
                    "frames": frames,
                    "outcome": episode.outcome,
                    "episode": logs.digest(result["episode"]),
                    "sha256": sha256(clip.read_bytes()).hexdigest(),
                }
            )
    d.require(names == {p.name for p in folder.glob("*.mp4")}, "video coverage")
    return {"selection": logs.digest(receipt), "examples": items}


def build(root, folder):
    d.require(not folder.exists(), "new video directory")
    folder.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        path = Path(tmp) / "videos"
        path.mkdir()
        with closing(sim.make_env(sim.PEG, False)) as raw:
            env = MatchedStarts(raw, root / "screen", replay=True)
            data = describe(root, path, env)
        logs.write(path / "index.json", data)
        path.rename(folder)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    for stage in ("screen", "search"):
        run.verify_stage(args.root, stage, history=not args.no_history)
    if args.verify:
        data = describe(args.root, args.out)
        d.require(data == logs.read(args.out / "index.json"), "published movie manifest")
    else:
        data = build(args.root, args.out)
    print("Verified", sum(len(r["clips"]) for r in data["examples"]), "clips")


if __name__ == "__main__":
    main()
