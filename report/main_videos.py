"""Render the first success and failure specified by the frozen example rule."""

import argparse
import hashlib
import json
import tempfile
from contextlib import closing
from pathlib import Path

import imageio_ffmpeg

from collection import amendment
from evaluator import recording, sandbox
from evaluator import simulator as sim
from report.evidence import _PRIVATE
from report.replay import fingerprint
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design, register, tables, workflow

NAMES = {sim.PEG: "peg", sim.PROCEDURAL: "kits", sim.TOOLHANG: "toolhang"}
METHODS = {"phase": "B", "clearance": "C", "fresh": "E"}


def _id(task, method, label):
    return f"{NAMES[task]}-{METHODS[method]}-{label}"


def _render(root, folder, env, job, example, name, slot):
    scene = example["scene"]
    path = root / "test" / job.key / f"{scene}.json"
    source = sandbox.load_source(workflow.program_path(root, job.key, slot))
    if _PRIVATE.search(source):
        raise ValueError(f"Check private content in {name}")
    policy = sandbox.identifier(source)
    if policy != example["policy"]:
        raise ValueError("Selected policy mismatch")
    saved = logs.read(path)
    episode, metadata = recording.read(path, expected_policy=policy)
    if saved["episode"]["outcome"] != example["outcome"]:
        raise ValueError("Wrong video outcome")
    # Independent isolated callback replay. Censored callbacks can stop at a
    # different point, so retain the original action stream and label that case.
    new = evaluation.evaluate(env, source, scene)
    exact = fingerprint(saved) == fingerprint(new)
    timing = None if exact else amendment.compare(saved, new)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        video = Path(temp) / f"{name}.mp4"
        recording.replay(env, episode, metadata, video)
        count, _ = imageio_ffmpeg.count_frames_and_secs(str(video))
        if count != len(episode.actions) + 1:
            raise ValueError("Unexpected frame count")
        artifact = {
            **example,
            "slot": slot,
            "video": video.name,
            "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "frames": count,
            "actions": len(episode.actions),
            "state_hashes": len(episode.state_hashes),
            "events": episode.milestones,
            "policy_error": episode.error_type,
            "fault": saved["fault"],
            "source": f"{name}.py.txt",
            "exact_policy_replay": exact,
            "timing_difference": timing,
            "record_fingerprint": fingerprint(saved),
        }
        video.rename(folder / video.name)
        (folder / artifact["source"]).write_bytes(source)
        return artifact


def _check_file(folder, entry):
    file = folder / entry["video"]
    frames, _ = imageio_ffmpeg.count_frames_and_secs(str(file))
    if (
        hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]
        or frames != entry["frames"]
        or frames != entry["actions"] + 1
        or frames != entry["state_hashes"]
        or sandbox.identifier((folder / entry["source"]).read_bytes()) != entry["policy"]
        or bool(entry["timing_difference"]) == entry["exact_policy_replay"]
    ):
        raise ValueError(f"Inconsistent replay files for {file.name}")


def verify(folder, examples):
    clips = logs.read(folder / "index.json")["examples"]
    names = set()
    for task in design.TASKS:
        for method in METHODS:
            for outcome, expected in examples[task][method].items():
                name = _id(task, method, outcome)
                names.add(name)
                entry = clips[name]
                if expected is None:
                    if entry is not None:
                        raise ValueError("Published a missing example")
                    continue
                if (
                    not entry
                    or any(entry[k] != v for k, v in expected.items())
                    or entry["video"] != f"{name}.mp4"
                    or entry["source"] != f"{name}.py.txt"
                ):
                    raise ValueError(f"Wrong example {name}")
                _check_file(folder, entry)
    if set(clips) != names:
        raise ValueError("Example coverage mismatch")
    return sum(v is not None for v in clips.values())


def render(root, data, folder):
    plan = data["manifest"]["identity"]["plan"]
    jobs = {j.key: j for j in design.jobs(plan)}
    examples = tables._examples(tables._rows(data, plan)[2])
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / "index.json"
    if index.exists():
        return verify(folder, examples)
    clips = {}
    for task in design.TASKS:
        entries = examples[task]
        if all(c is None for group in entries.values() for c in group.values()):
            for method in METHODS:
                for label in entries[method]:
                    clips[_id(task, method, label)] = None
            continue
        with closing(
            MatchedStarts(sim.make_env(task, False), root / "test" / task, replay=True)
        ) as env:
            for method in METHODS:
                for label, example in entries[method].items():
                    name = _id(task, method, label)
                    if not example:
                        clips[name] = None
                        continue
                    receipt = folder / f"{name}.json"
                    if receipt.exists():
                        item = logs.read(receipt)
                        if (
                            item["video"] != f"{name}.mp4"
                            or item["source"] != f"{name}.py.txt"
                            or any(item[k] != v for k, v in example.items())
                        ):
                            raise ValueError(f"Different example {name}")
                        _check_file(folder, item)
                    else:
                        job = jobs[example["job"]]
                        item = _render(
                            root, folder, env, job, example, name, data["test"][job.key]["slot"]
                        )
                        logs.write(receipt, item)
                    clips[name] = item
                    print(name, example["job"], example["scene"], item["frames"], flush=True)
    logs.write(index, {"study": plan["id"], "examples": clips})
    return verify(folder, examples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument("--rehearsal", type=Path)
    opt.add_argument("--verify", type=Path, help="Directory of registered tables, offline")
    args = parser.parse_args()
    if args.verify:
        summary = json.loads((args.verify / "summary.json").read_text())
        count = verify(args.directory, summary["examples"])
    else:
        with amendment.applied():
            data = workflow.run("test", rehearsal_root=args.rehearsal, audit=True)
        count = render(args.rehearsal or register.ROOT, data, args.directory)
    print(f"Verified {count} recorded examples and {18 - count} absent cells")


if __name__ == "__main__":
    main()
