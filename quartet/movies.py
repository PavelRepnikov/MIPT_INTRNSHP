"""Paired held-out examples selected by the protocol, replayed from the original commands."""

import argparse
import hashlib
import tempfile
from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, sandbox
from evaluator import simulator as sim
from report import evidence
from search import logs
from search.resets import MatchedStarts
from study import design, workflow

from . import protocol, runner

HERE = protocol.HERE / "videos"
INVALID = {"empty", "interrupted"}


def select(data):
    weights = {
        k: p
        for g in data["selection"]["groups"]
        for k, p in zip(g["jobs"], g["methods"]["rule"]["deployed"], strict=True)
    }
    jobs = list(design.jobs(data["manifest"]["identity"]["plan"]))
    selected = {}
    for arm in protocol.ARMS:
        selected[arm] = None
        ordered = sorted((j for j in jobs if j.condition == arm), key=lambda j: weights[j.key] == 0)
        for job in ordered:
            panel = data["test"][job.key]
            valid = [t for t in panel["trials"] if t["outcome"] not in INVALID]
            solved = next((x for x in valid if x["outcome"] == "success"), None)
            failed = next((x for x in valid if x["outcome"] != "success"), None)
            if solved is not None and failed is not None:
                selected[arm] = {
                    "rep": job.repetition,
                    "group": (job.repetition - 1) // 4 + 1,
                    "job": job.key,
                    "policy": panel["policy"],
                    "slot": panel["slot"],
                    "checkpoint": panel["checkpoint"],
                    "deployment_units": weights[job.key],
                    "fallback": not weights[job.key],
                    "success": solved,
                    "failure": failed,
                }
                break
    return selected


def materialize(root, pick, kind, arm, env, directory):
    role = pick[kind]
    key = pick["job"]
    policy = pick["policy"]
    scene = role["scene"]
    path = root / "test" / key / f"{scene}.json"
    ep, meta = recording.read(path, expected_policy=policy)
    source = sandbox.load_source(workflow.program_path(root, key, pick["slot"]))
    if (
        ep.task != sim.PEG
        or ep.seed != scene
        or ep.outcome != role["outcome"]
        or len(ep.actions) != role["steps"]
        or ep.milestones != role["events"]
        or sandbox.identifier(source) != policy
        or evidence._PRIVATE.search(source)
    ):
        raise ValueError("Invalid program or episode")
    target = directory / f"{arm}-{kind}.mp4"
    raw = directory / f"{arm}.py.txt"
    if env is not None:
        recording.replay(env, ep, meta, target)
        if not raw.exists():
            with raw.open("xb") as stream:
                stream.write(source)
    if raw.read_bytes() != source or imageio_ffmpeg.count_frames_and_secs(str(target))[
        0
    ] != 1 + len(ep.actions):
        raise ValueError("Different clip length or source")
    return {
        "file": target.name,
        "source": raw.name,
        "scene": scene,
        "frames": 1 + len(ep.actions),
        "outcome": ep.outcome,
        "record": logs.digest(logs.read(path)),
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "trace": logs.digest([ep.actions, ep.state_hashes, ep.reset_sensor_hash]),
    }


def describe(data, root, directory, *, render=False):
    selected = select(data)
    viewer = (
        closing(MatchedStarts(sim.make_env(sim.PEG, False), root / "test" / sim.PEG, replay=True))
        if render
        else nullcontext()
    )
    clips = {}
    with viewer as env:
        for arm, pick in selected.items():
            if pick:
                for kind in ("success", "failure"):
                    clips[f"{arm}-{kind}"] = materialize(root, pick, kind, arm, env, directory)
    return {
        "selection": logs.digest(data["selection"]),
        "rule": logs.digest((protocol.HERE / "PROTOCOL.md").read_text()),
        "examples": selected,
        "clips": clips,
    }


def portable(directory=HERE):
    data = logs.read(directory / "index.json")
    files = {"index.json"}
    for arm in protocol.ARMS:
        pair = data["examples"][arm]
        if pair:
            raw = directory / f"{arm}.py.txt"
            if sandbox.identifier(raw.read_bytes()) != pair["policy"]:
                raise ValueError("Different program for video")
            for kind in ("success", "failure"):
                path = directory / f"{arm}-{kind}.mp4"
                clip = data["clips"][path.stem]
                role = pair[kind]
                if (
                    clip["file"] != path.name
                    or clip["source"] != raw.name
                    or clip["scene"] != role["scene"]
                    or clip["outcome"] != role["outcome"]
                    or (clip["outcome"] == "success") != (kind == "success")
                    or clip["frames"] != role["steps"] + 1
                    or hashlib.sha256(path.read_bytes()).hexdigest() != clip["sha256"]
                    or imageio_ffmpeg.count_frames_and_secs(str(path))[0] != clip["frames"]
                ):
                    raise ValueError("Video evidence changed")
                files.update([raw.name, path.name])
    if {p.name for p in directory.iterdir()} != files:
        raise ValueError("Unexpected video files")
    return data


def verify(data, root, directory=HERE):
    expected = describe(data, root, directory)
    if portable(directory) != expected:
        raise ValueError("Video selection or episode changed")
    print("Verified", len(expected["clips"]), "illustrations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    data = runner.run("test", audit=True)
    if args.render:
        if args.out.exists():
            raise FileExistsError("Use a new render directory")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
            folder = Path(temp) / "clips"
            folder.mkdir()
            logs.write(folder / "index.json", describe(data, protocol.ROOT, folder, render=True))
            verify(data, protocol.ROOT, folder)
            folder.rename(args.out)
    else:
        verify(data, protocol.ROOT, args.out)


if __name__ == "__main__":
    main()
