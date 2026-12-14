"""Independently execute a saved proposal. Never modify, credit or resume the study."""

import argparse
import json
import tempfile
import time
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from experiments import config, records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import evidence
from .replay import fingerprint


def check_prefix(root, reference):
    """Verify the archived subset offline. Only fresh physics can check extra executions."""
    data = logs.read(reference)
    manifest, result = records.results(root)
    jobs = {j.key: j.config for j in config.build(manifest["spec"]).jobs}
    key, slot = data["job"], data["slot"]
    if key not in jobs or slot < 1 or slot > jobs[key].slots:
        raise ValueError("No matching search proposal")
    folder = root / "searches" / key
    proposal = logs.read(folder / "checkpoint.json")["history"][slot - 1]
    trials = data["trials"]
    if (
        data["original_evidence"] != result["evidence"]
        or data["study"] != manifest["spec"]["id"]
        or data["policy"] != proposal["policy"]
        or data["status"] != proposal["status"]
        or data["credited_successes"] != proposal["successes"]
        or [t["scene"] for t in trials] != list(jobs[key].scenes)
        or data["episodes"] != len(trials)
        or data["actions"] != sum(t["actions"] for t in trials)
    ):
        raise ValueError("Recheck disagrees with proposal or budget")
    matched = 0
    for trial in trials:
        saved = logs.folder(folder, slot) / f"{trial['scene']}.json"
        if not saved.exists():
            if trial["matched_original"] is not None:
                raise ValueError("No earlier episode to compare")
            continue
        record = logs.read(saved)
        ep = record["episode"]
        if (
            trial["matched_original"] is not True
            or trial["digest"] != fingerprint(record)
            or trial["actions"] != len(ep["actions"])
            or trial["milestones"] != ep["milestones"]
            or trial["outcome"] != ep["outcome"]
        ):
            raise ValueError("Recheck disagrees with the original episode")
        matched += 1
    return {"matched": matched, "additional": len(trials) - matched}


def repeat(root, key, slot, *, scene=None, video=None):
    """Use CPU isolation and the same checked reset inputs, including for missing scenes."""
    manifest, result = records.results(root)
    jobs = {j.key: j.config for j in config.build(manifest["spec"]).jobs}
    if key not in jobs or slot < 1 or slot > jobs[key].slots:
        raise ValueError("Choose a recorded job and proposal")
    cfg = jobs[key]
    folder = root / "searches" / key
    path = logs.folder(folder, slot)
    row = logs.read(folder / "checkpoint.json")["history"][slot - 1]
    source = sandbox.load_source(path / "program.py")
    if sandbox.identifier(source) != row["policy"]:
        raise ValueError("Stored source does not match the proposal")
    if (scene is not None and scene not in cfg.scenes) or (video and scene is None):
        raise ValueError("Choose a single search scene for video")
    if video and (video.exists() or not (path / f"{scene}.json").exists()):
        raise ValueError("Choose a previously recorded scene and a new video path")
    if video:
        video.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    env = MatchedStarts(sim.make_env(cfg.task, False), folder, replay=True)
    trials = []
    try:
        for seed in cfg.scenes if scene is None else [scene]:
            actual = evaluation.evaluate(
                env,
                source,
                seed,
                diagnose=bool(cfg.condition),
                camera=cfg.camera_clearance,
                entry=cfg.placement_entry,
            )
            digest = fingerprint(actual)
            old = path / f"{seed}.json"
            if old.exists() and digest != fingerprint(logs.read(old)):
                raise ValueError(f"Proposal diverged on scene {seed}")
            episode = actual["episode"]
            trials.append(
                {
                    "scene": seed,
                    "matched_original": True if old.exists() else None,
                    "digest": digest,
                    "outcome": episode["outcome"],
                    "actions": len(episode["actions"]),
                    "milestones": episode["milestones"],
                }
            )
            if video:
                saved, meta = recording.read(old, expected_policy=row["policy"])
                recording.replay(env, saved, meta, video)
    finally:
        env.close()
    return {
        "study": manifest["spec"]["id"],
        "original_evidence": result["evidence"],
        "job": key,
        "slot": slot,
        "status": row["status"],
        "policy": row["policy"],
        "credited_successes": row["successes"],
        "episodes": len(trials),
        "actions": sum(t["actions"] for t in trials),
        "trials": trials,
        "elapsed_s": time.monotonic() - started,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--job", required=True)
    parser.add_argument("--slot", type=int, required=True)
    parser.add_argument("--scene", type=int, help="default is all search scenes")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--output", type=Path, help="write a separate verification record")
    parser.add_argument("--reference", type=Path, help="compare to an earlier verification")
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "search"
        evidence.unpack(args.archive, root)
        actual = repeat(root, args.job, args.slot, scene=args.scene, video=args.video)
    if args.reference:
        expected = logs.read(args.reference)
        if expected != {**actual, "elapsed_s": expected["elapsed_s"]}:
            raise ValueError("The new executions differ from the prior verification")
    if args.output:
        logs.write(args.output, actual)
    print(json.dumps(actual, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
