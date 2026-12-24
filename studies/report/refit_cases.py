"""Replay a fixed set of development examples comparing the generated placement edits."""

import argparse
import hashlib
import tempfile
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, sandbox
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts
from study import register

from . import evidence, refit_eval
from .refit_plan import PLAN, ROOT, TASK

RULES = ("first", "gained", "lost", "depends", "reversed")


def choose(policies, scenes, values):
    """Retain the first complete example and each first discordance, in panel order."""
    chosen = {}
    counts = dict.fromkeys(RULES, 0)
    for scene in scenes:
        trials = {name: values[source, scene] for name, source in policies.items()}
        if any(t["lost"] for t in trials.values()):
            continue
        parent, child, masked = (trials[s]["native"] for s in ("parent", "full", "hide_peg"))
        conditions = (
            True,
            child and not parent,
            parent and not child,
            child and not masked,
            masked and not child,
        )
        for key, match in zip(RULES, conditions, strict=True):
            if match:
                if not counts[key]:
                    chosen.setdefault(scene, []).append(key)
                counts[key] += 1
    return chosen, counts


def pairs(plan, cases):
    values = {(case["policy"], case["scene"]): case for case in cases}
    programs = {(p["job"], p["role"]): p for p in plan["programs"]}
    if len(values) != len(cases) or len(programs) != len(plan["programs"]):
        raise ValueError("Nonunique programs or trials")
    for p in plan["programs"]:
        if p["role"] != "parent":
            continue
        job = p["job"]
        selected = programs[job, "selected"]
        policies = {"parent": p["conditions"]["full"], **selected["conditions"]}
        chosen, counts = choose(policies, plan["panels"][TASK], values)
        yield {
            "job": job,
            "repetition": p["repetition"],
            "parent_slot": p["slot"],
            "child_slot": selected["slot"],
            "counts": counts,
            "policies": policies,
            "examples": [{"scene": s, "reasons": why} for s, why in chosen.items()],
        }


def prefix(left, right):
    """Compare exact commands. Equal prefixes must also have equal physical states."""
    a, b = left.actions, right.actions
    n = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    if (
        left.reset_sensor_hash != right.reset_sensor_hash
        or left.state_hashes[: n + 1] != right.state_hashes[: n + 1]
    ):
        raise ValueError("Unmatched physical trajectory before first different action")
    return n


def clip_name(policy, scene):
    return f"{policy.removeprefix('candidate:')[:16]}-{scene}.mp4"


def _clip(folder, env, episode, metadata, item, source):
    name = clip_name(item["policy"], episode.seed)
    path = folder / name
    raw = folder / name.replace(".mp4", ".py.txt")
    if env is not None:
        recording.replay(env, episode, metadata, path)
        with raw.open("xb") as file:
            file.write(source)
    if raw.read_bytes() != source or sandbox.identifier(source) != item["policy"]:
        raise ValueError("Video source mismatch")
    frames, _ = imageio_ffmpeg.count_frames_and_secs(str(path))
    if frames != 1 + len(episode.actions):
        raise ValueError("Wrong video length")
    return {
        "file": name,
        "source": raw.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "frames": frames,
        "events": episode.milestones,
        "outcome": episode.outcome,
        "policy": item["policy"],
        "scene": episode.seed,
        "trace": logs.digest([episode.actions, episode.state_hashes, episode.reset_sensor_hash]),
    }


def evidence_for(folder, plan, cases, usage, *, render=False):
    selected = list(pairs(plan, cases))
    rules = PLAN.with_name("CASES.md")
    spec = register.publication(rules)
    register.git("merge-base", "--is-ancestor", spec, usage["code_revision"])
    schedule = {item["policy"]: item for item in plan["schedule"]}
    clips = {}
    stage = ROOT / "development"
    viewer = (
        closing(MatchedStarts(sim.make_env(TASK, False), stage / TASK, replay=True))
        if render
        else nullcontext()
    )
    with viewer as env:
        for record in selected:
            for example in record["examples"]:
                scene = example["scene"]
                streams = {}
                paths = {}
                for kind, policy in record["policies"].items():
                    item = schedule[policy]
                    source = refit_eval.intervention(register.ROOT, item)
                    if evidence._PRIVATE.search(source):
                        raise ValueError("Inspect unexpected private content")
                    path = stage / item["job"] / str(item["slot"]) / f"{scene}.json"
                    episode, metadata = recording.read(path, expected_policy=policy)
                    if episode.seed != scene or episode.task != TASK:
                        raise ValueError("Different video layout or task")
                    streams[kind] = episode
                    name = clip_name(policy, scene)
                    if name not in clips:
                        clips[name] = _clip(folder, env, episode, metadata, item, source)
                    elif clips[name]["policy"] != policy:
                        raise ValueError("Ambiguous video name")
                    paths[kind] = name
                example["videos"] = paths
                example["common_actions"] = {
                    k: prefix(ep, streams["full"]) for k, ep in streams.items()
                }
                if render:
                    print(record["job"], scene, example["reasons"], flush=True)
    if {n.name for n in folder.glob("*.mp4")} != set(clips):
        raise ValueError("Unexpected video files")
    return {
        "study": plan["study"],
        "plan": logs.digest(plan),
        "seal": usage["seal"],
        "specification": spec,
        "pairs": selected,
        "videos": clips,
    }


def verify(folder, plan, cases, usage):
    expected = evidence_for(folder, plan, cases, usage)
    actual = logs.read(folder / "index.json")
    if actual != expected:
        raise ValueError("Video evidence differs from the original journal")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    cases, usage = refit_eval.run(audit=True)
    plan = logs.read(PLAN)
    folder = args.directory
    if not args.verify:
        if folder.exists():
            raise FileExistsError(folder)
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            work = Path(tmp) / "videos"
            work.mkdir()
            media = evidence_for(work, plan, cases, usage, render=True)
            logs.write(work / "index.json", media)
            work.rename(folder)
    media = verify(folder, plan, cases, usage)
    wins = Counter(v["outcome"] for v in media["videos"].values())
    print(len(media["pairs"]), "pairs,", len(media["videos"]), "distinct videos", dict(wins))


if __name__ == "__main__":
    main()
