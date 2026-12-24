"""Where did incomplete dispatches occur? Run on a verified, sealed journal."""

import argparse
from itertools import groupby
from pathlib import Path

from search import logs
from study import design, register, workflow

from .diagnostics import _csv


def dispatches(root, plan, stage):
    """Use the original job, proposal/checkpoint and chunk order, even after restore."""
    logs.read(root / stage / "seal.json")
    folder = root / "dispatch" / stage
    order = {job.key: i for i, job in enumerate(design.jobs(plan))}
    indexed = {}
    for path in folder.rglob("intent.json"):
        info = logs.read(path)
        batch = info["batch"]
        key = batch["key"]
        slot = 0 if stage == "test" else int(Path(batch["path"]).name)
        offset = int(path.parent.name.removeprefix("batch-"))
        index = order[key], slot, offset
        if index in indexed or batch["stage"] != stage:
            raise ValueError(f"Unordered dispatch at {path}")
        scenes = batch["scenes"][int(info["skip_first"]) :]
        missing = [s for s in scenes if not (path.parent / f"{s}.json").is_file()]
        partial = not path.with_name("complete.json").is_file()
        if missing and not partial:
            raise ValueError(f"Missing completed scene at {path}")
        indexed[index] = {
            "stage": stage,
            "task": key.split("/")[0],
            "job": key,
            "slot_or_checkpoint": slot or None,
            "start": offset,
            "utc": info["utc"],
            "dispatched": len(scenes),
            "partial": int(partial),
            "missing": len(missing),
            "missing_scenes": " ".join(map(str, missing)),
        }
    return [indexed[i] for i in sorted(indexed)]


def positions(rows):
    """Count consecutive batches on this task, restarting after a process interruption."""
    previous = None
    stretch = 0
    for row in rows:
        current = row["stage"], row["task"]
        if previous != current:
            stretch += 1
            index = 0
        index += 1
        yield {
            **row,
            "stretch": stretch,
            "position": index,
            "window": "1-5" if index <= 5 else "6+",
        }
        previous = None if row["partial"] else current


def summarize(rows):
    def group(r):
        return r["stage"], r["task"], r["window"]

    for key, items in groupby(sorted(rows, key=group), group):
        part = list(items)
        yield {
            "stage": key[0],
            "task": key[1],
            "window": key[2],
            "stretches": len({r["stretch"] for r in part}),
            "batches": len(part),
            "partial_batches": sum(r["partial"] for r in part),
            "dispatched_scenes": sum(r["dispatched"] for r in part),
            "missing_scenes": sum(r["missing"] for r in part),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--root", type=Path, default=register.ROOT)
    args = parser.parse_args()
    plan = logs.read(args.root / "manifest.json")["identity"]["plan"]
    rows = list(positions(r for s in workflow.STAGES for r in dispatches(args.root, plan, s)))
    args.destination.mkdir(parents=True, exist_ok=False)
    _csv(args.destination / "batches.csv", rows)
    _csv(args.destination / "summary.csv", list(summarize(rows)))


if __name__ == "__main__":
    main()
