"""Independently execute recorded policies without writing to a scored stage."""

import sys
from collections import Counter
from contextlib import closing

from evaluator import recording, sandbox
from evaluator import simulator as sim
from report.replay import fingerprint
from search import evaluation, logs
from search.resets import MatchedStarts

from . import design, workflow


def _cases(root, job, data, stage):
    folder = root / stage / job.key
    result = data[stage][job.key]
    if stage == "search":
        for proposal in result["proposals"]:
            slot = proposal["slot"]
            path = logs.folder(folder, slot)
            for trial in logs.read(path / "decision.json")["trials"]:
                key = trial["seed"]
                yield slot, key, path / f"{key}.json"
        return
    for panel in result["curve"] if stage == "validation" else [result]:
        path = folder / str(panel["checkpoint"]) if stage == "validation" else folder
        for trial in panel["trials"]:
            if trial["outcome"] not in ("empty", "interrupted"):
                key = trial["scene"]
                yield panel["slot"], key, path / f"{key}.json"


def _run(env, root, job, case, stage, video):
    slot, seed, file = case
    source = sandbox.load_source(workflow.program_path(root, job.key, slot))
    record = logs.read(file)
    repeated = evaluation.evaluate(
        env,
        source,
        seed,
        diagnose=stage == "search",
        camera=stage == "search" and job.camera_clearance,
        entry=stage == "search" and job.placement_entry,
    )
    if fingerprint(repeated) != fingerprint(record):
        raise ValueError(f"Different execution on {job.key} in {stage} at {slot}/{seed}")
    if video:
        episode, metadata = recording.read(file, expected_policy=sandbox.identifier(source))
        recording.replay(env, episode, metadata, video)
    return {
        "actions": len(record["episode"]["actions"]),
        "state_hashes": len(record["episode"]["state_hashes"]),
        "episodes": 1,
        "native": int(record["success"]),
    }


def check(root, data, *, key=None, scene=None, video=None):
    """Check all saved trials, or one specified test episode with optional video."""
    if (key is None) != (scene is None) or video and not key:
        raise ValueError("Choose one test job and scene together, or replay all trials")
    plan = data["manifest"]["identity"]["plan"]
    totals = Counter()
    for stage in ("test",) if key else workflow.STAGES:
        partial = Counter()
        for task in design.TASKS:
            cases = [
                (job, case)
                for job in design.jobs(plan)
                if job.task == task and (not key or key == job.key)
                for case in _cases(root, job, data, stage)
                if not key or scene == case[1]
            ]
            if not cases:
                continue
            with closing(
                MatchedStarts(sim.make_env(task, False), root / stage / task, replay=True)
            ) as env:
                for idx, (job, case) in enumerate(cases, 1):
                    partial.update(_run(env, root, job, case, stage, video))
                    if not key and (idx % 100 == 0 or idx == len(cases)):
                        print(
                            f"Verified {stage} {task} {idx}/{len(cases)}",
                            file=sys.stderr,
                            flush=True,
                        )
        expected = data["stages"][stage]["counts"]
        if not key and any(
            partial[f] != expected.get(f, 0)
            for f in ("actions", "state_hashes", "episodes", "native")
        ):
            raise ValueError("Incomplete independent replay")
        totals.update(partial)
    if key and totals["episodes"] != 1:
        raise ValueError("Choose a recorded test trial from the sealed study")
    return dict(totals)
