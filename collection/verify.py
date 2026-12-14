"""Cross-check extra dispatch receipts against a sealed study stage.

This augments the independent 'study audit' check. It never accepts a different
score, releases an allocation or causes a replay.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from search import logs
from study import design, register, workflow
from study.rollouts import LOST

from . import pool


def verify(root, stage):
    plan = logs.read(root / "manifest.json")["identity"]["plan"]
    canonical = root / stage
    logs.read(canonical / "seal.json")
    side = root / "dispatch" / stage
    if logs.read(side / "implementation.json") != pool.implementation():
        raise ValueError(f"{stage} scheduler mismatch")
    jobs = {job.key: job for job in design.jobs(plan)}
    counts = Counter()
    seen = set()
    for path in sorted(side.rglob("intent.json")):
        folder = path.parent
        target = folder.parent.relative_to(side)
        offset = int(folder.name.removeprefix("batch-"))
        job = jobs["/".join(target.parts[:3])]
        scenes = plan["panels"][job.task][stage]
        meta = logs.read(path)
        batch = meta["batch"]
        if stage == "search":
            policy = logs.read(canonical / target / "decision.json")["policy"]
        else:
            panel = logs.read(canonical / job.key / "panel.json")
            if stage == "validation":
                panel = next(v for v in panel["curve"] if v["checkpoint"] == int(target.name))
            policy = panel["policy"]
        expected = {
            "stage": stage,
            "key": job.key,
            "path": str(target),
            "search": stage == "search",
            "policy": policy,
            "scenes": scenes[offset : offset + pool.WIDTH],
        }
        if batch != expected or offset < 0 or offset >= len(scenes) or offset % pool.WIDTH:
            raise ValueError(f"Inconsistent reservation {folder}")
        counts["batches"] += 1
        done = folder / "complete.json"
        if done.exists():
            receipt = logs.read(done)
            keys = {str(s) for s in batch["scenes"][int(meta["skip_first"]) :]}
            if receipt["batch"] != logs.digest(meta) or set(receipt["results"]) != keys:
                raise ValueError(f"Different completion binding for {folder}")
            counts["complete"] += 1
            counts["dispatch_seconds"] += receipt["seconds"]
        else:
            counts["partial"] += 1
        stopped = False
        for scene in batch["scenes"]:
            item = pool.staged(folder, batch, scene)
            record = canonical / target / f"{scene}.json"
            if record in seen:
                raise ValueError(f"Duplicate reservation for {record}")
            seen.add(record)
            if stopped:
                if record.exists():
                    raise ValueError(f"Search continued after interruption in {folder}")
                counts["discarded" if item != LOST else "unreturned"] += 1
            elif not record.exists() or logs.read(record) != item:
                raise ValueError(f"Unmatched dispatch for {record}")
            elif item == LOST:
                counts["lost"] += 1
                stopped = stage == "search"
            else:
                counts["confirmed"] += 1
    for path in canonical.rglob("*.json"):
        if path.stem.isdigit() and path not in seen:
            if logs.read(path) != LOST:
                raise ValueError(f"Undispatched result in {path}")
            counts["lost_before_dispatch"] += 1
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=register.ROOT)
    parser.add_argument("--stage", choices=workflow.STAGES)
    args = parser.parse_args()
    for stage in [args.stage] if args.stage else workflow.STAGES:
        print(stage, json.dumps(verify(args.root, stage), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
