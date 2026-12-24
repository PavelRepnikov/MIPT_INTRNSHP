"""Show both directions of the frozen video comparisons on their original starts."""

import argparse
import hashlib
from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, sandbox
from evaluator import simulator as sim
from report import evidence, refit_cases
from search import evaluation, logs
from search.resets import MatchedStarts
from study import design, register, workflow

from . import probe, protocol, runner

RULE = protocol.HERE / "EXAMPLES.md"
HERE = protocol.HERE / "videos"
ABSENT = ("interrupted", "empty")


def index(jobs, test):
    result = {}
    for job in jobs:
        selection = test[job.key]
        for trial in selection["trials"]:
            if trial["outcome"] in ABSENT:
                continue
            result[job.repetition, trial["scene"], job.condition] = {
                "job": job.key,
                "arm": job.condition,
                "rep": job.repetition,
                "slot": selection["slot"],
                "scene": trial["scene"],
                "outcome": trial["outcome"],
                "policy": selection["policy"],
            }
    return result


def examples(plan, test, removal, comparisons):
    jobs = list(design.jobs(plan))
    trials = index(jobs, test)
    choices = {
        f"{arm}-{label}": None for arm in protocol.METHODS for label in ("success", "failure")
    }
    choices.update({"wrist-only": None, "phase-only": None})
    for (rep, scene, arm), value in trials.items():
        win = value["outcome"] == "success"
        name = f"{arm}-{'success' if win else 'failure'}"
        if choices[name] is None:
            choices[name] = {arm: value}
        if arm == "wrist":
            phase = trials.get((rep, scene, "phase"))
            if (
                not phase
                or phase["policy"] == value["policy"]
                or (phase["outcome"] == "success") == win
            ):
                continue
            name = "wrist-only" if win else "phase-only"
            if choices[name] is None:
                choices[name] = {"phase": phase, "wrist": value}
    choices.update({"full-only": None, "hidden-only": None})
    by_job = {r["job"]: r for r in removal["programs"]}
    table = {(r["job"], r["scene"]): r for r in comparisons}
    for job in jobs:
        for scene in removal["scenes"]:
            row = table.get((job.key, scene))
            if not row or row["first_change"] is None:
                continue
            a, b = row["full"], row["hidden"]
            if {a, b}.intersection((*evaluation.ERRORS, *ABSENT)) or (a == "success") == (
                b == "success"
            ):
                continue
            name = "full-only" if a == "success" else "hidden-only"
            if choices[name] is None:
                item = by_job[job.key]
                choices[name] = {
                    k: {
                        "job": job.key,
                        "rep": job.repetition,
                        "arm": job.condition,
                        "slot": item["slot"],
                        "scene": scene,
                        "outcome": row[k],
                        "policy": item[version],
                    }
                    for k, version in (("full", "full"), ("hidden", probe.MASK))
                }
    return choices


def input_files(value, diagnostic, schedule):
    policy, scene = value["policy"], value["scene"]
    if diagnostic:
        case = schedule[policy]
        folder = probe.ROOT / "development" / case["job"] / str(case["slot"])
        source = probe.source(case)
    else:
        folder = protocol.ROOT / "test" / value["job"]
        source = sandbox.load_source(
            workflow.program_path(protocol.ROOT, value["job"], value["slot"])
        )
    if sandbox.identifier(source) != policy or evidence._PRIVATE.search(source):
        raise ValueError("Check replay source")
    path = folder / f"{scene}.json"
    episode, metadata = recording.read(path, expected_policy=policy)
    if episode.seed != scene or episode.outcome != value["outcome"] or episode.task != sim.PEG:
        raise ValueError("Different video episode")
    return episode, metadata, source


def comparison(episodes):
    if len(episodes) == 1:
        return None
    a, b = episodes
    same = refit_cases.prefix(a, b)
    return {
        "common_commands": same,
        "change": same if same < min(len(a.actions), len(b.actions)) else None,
    }


def build(data, diagnostic, out, *, render):
    plan = data["manifest"]["identity"]["plan"]
    removal, cases, _ = diagnostic
    _, pairs = probe.compare(removal, cases)
    selected = examples(plan, data["test"], removal, pairs)
    schedule = {item["policy"]: item for item in removal["schedule"]}
    clips, matches = {}, {}
    for is_probe, stage in ((False, protocol.ROOT / "test"), (True, probe.ROOT / "development")):
        viewer = (
            closing(MatchedStarts(sim.make_env(sim.PEG, False), stage / sim.PEG, replay=True))
            if render
            else nullcontext()
        )
        with viewer as env:
            for label, item in selected.items():
                if is_probe != (label in ("full-only", "hidden-only")):
                    continue
                if item is None:
                    matches[label] = None
                    continue
                records, episodes = {}, []
                for key, value in item.items():
                    episode, metadata, source = input_files(value, is_probe, schedule)
                    name = refit_cases.clip_name(value["policy"], value["scene"])
                    episodes.append(episode)
                    records[key] = {**value, "file": name}
                    if name in clips:
                        identity = logs.digest(
                            [episode.actions, episode.state_hashes, episode.reset_sensor_hash]
                        )
                        if (
                            clips[name]["policy"] != value["policy"]
                            or identity != clips[name]["trace"]
                            or clips[name]["outcome"] != episode.outcome
                        ):
                            raise ValueError("Conflicting repeated video")
                    else:
                        clips[name] = refit_cases._clip(out, env, episode, metadata, value, source)
                matches[label] = {"examples": records, "prefix": comparison(episodes)}
    return {"rule": logs.digest(RULE.read_text()), "matches": matches, "clips": clips}


def portable(directory=HERE):
    saved = logs.read(directory / "index.json")
    if saved["rule"] != logs.digest(RULE.read_text()):
        raise ValueError("Changed example rule")
    expected = {"index.json"}
    for name, item in saved["clips"].items():
        video = directory / name
        source = directory / item["source"]
        if (
            name != refit_cases.clip_name(item["policy"], item["scene"])
            or item["file"] != name
            or source.name != name.replace(".mp4", ".py.txt")
            or source.parent != directory
            or sandbox.identifier(source.read_bytes()) != item["policy"]
            or hashlib.sha256(video.read_bytes()).hexdigest() != item["sha256"]
            or imageio_ffmpeg.count_frames_and_secs(str(video))[0] != item["frames"]
        ):
            raise ValueError(f"Different source or film {name}")
        expected.update((name, source.name))
    if {p.name for p in directory.iterdir()} != expected:
        raise ValueError("Different clip set")
    return saved


def check(data, diagnostic, directory=HERE):
    current = portable(directory)
    if build(data, diagnostic, directory, render=False) != current:
        raise ValueError("Example coverage or source mismatch")
    print("Verified", len(current["clips"]), "distinct clips")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    register.git(
        "merge-base",
        "--is-ancestor",
        register.publication(RULE),
        register.publication(protocol.SELECTION) + "^",
    )
    data = runner.run("test", audit=True)
    diagnostic = probe.run(audit=True)
    if args.render:
        args.out.mkdir(parents=True)
        record = build(data, diagnostic, args.out, render=True)
        logs.write(args.out / "index.json", record)
    check(data, diagnostic, args.out)


if __name__ == "__main__":
    main()
