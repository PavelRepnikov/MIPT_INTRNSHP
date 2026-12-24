"""Reexecute the fixed panel or render matched cases, without sending model requests."""

import argparse
import json
import tempfile
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import evidence, transfer, transfer_audit
from .replay import fingerprint
from .transfer_audit import JOURNAL, PUBLISHED


def _cases(rows):
    by_key = defaultdict(list)
    for row in rows:
        if row["trace_sha256"]:
            by_key[row["program"]].append(row)
    return by_key


def _receipt(key, batch):
    return {
        "program": key,
        "episodes": len(batch),
        "successes": sum(t["success"] for t in batch),
        "actions": sum(t["steps"] for t in batch),
        "trace_sha256": logs.digest([[t["scene"], t["trace_sha256"]] for t in batch]),
    }


def verify(summary, rows, saved):
    expected = [_receipt(k, b) for k, b in _cases(rows).items()]
    if saved["evidence"] != summary["evidence"] or saved["checks"] != expected:
        raise ValueError("Fixed panel replay record differs from the original journal")
    counts = {f: sum(r[f] for r in expected) for f in ("actions", "successes", "episodes")}
    counts["state_hashes"] = counts["episodes"] + counts["actions"]
    if counts != summary["counts"]:
        raise ValueError("Incomplete fixed panel replay coverage")
    return counts


def _rerun(env, source, batch):
    for trial in batch:
        actual = evaluation.evaluate(env, source, trial["scene"])
        if fingerprint(actual) != trial["trace_sha256"]:
            raise ValueError(f"Different execution on {trial['program']} scene {trial['scene']}")


def replay(env, programs, summary, rows, *, work=None):
    if work:
        work.mkdir(parents=True, exist_ok=True)
    identity = {
        "evidence": summary["evidence"],
        "code": records.code(),
        "replay": records.file_hash(Path(__file__)),
    }
    groups = _cases(rows)
    jobs = []
    elapsed = 0.0
    for i, (key, batch) in enumerate(groups.items(), 1):
        save = work / f"{key}.json" if work else None
        print(f"Replay {i}/{len(groups)} {key}", flush=True)
        record = {
            **identity,
            "checked": _receipt(key, batch),
            "policy": sandbox.identifier(programs[key]),
        }
        if save and save.exists():
            cached = logs.read(save)
            seconds = cached.pop("seconds")
            if cached != record:
                raise ValueError("Different execution or implementation in replay checkpoint")
        else:
            start = time.monotonic()
            _rerun(env, programs[key], batch)
            seconds = time.monotonic() - start
            if save:
                logs.write(save, {**record, "seconds": seconds})
        elapsed += seconds
        jobs.append(record["checked"])
    result = {"evidence": summary["evidence"], "checks": jobs, "simulation_s": round(elapsed, 3)}
    verify(summary, rows, result)
    return result


def videos(env, root, design, summary, output):
    output.mkdir(parents=True)
    for direction, before, after, scene in summary["examples"]:
        for key in (before, after):
            ep, meta = recording.read(
                root / key / f"{scene}.json", expected_policy=design["policies"][key]
            )
            name = f"{key}-{scene}.mp4"
            recording.replay(env, ep, meta, output / name)
            print(direction, name, ep.outcome, len(ep.actions), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=PUBLISHED)
    parser.add_argument("--work", type=Path, help="resume completed program checks")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="reexecute and save a new receipt")
    mode.add_argument("--reference", type=Path, help="reexecute and compare to an earlier receipt")
    mode.add_argument("--videos", type=Path, help="render only the prespecified examples")
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    if args.videos and args.work:
        parser.error("--work applies only to full program reexecution")
    design, programs = transfer.frozen()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "journal"
        evidence.extract_archive(args.source / JOURNAL, root, transfer_audit._allowed(design))
        summary, _, rows = transfer_audit.check(root, design)
        if args.reference:
            verify(summary, rows, logs.read(args.reference))
        with closing(MatchedStarts(sim.make_env(design["task"], False), root, replay=True)) as env:
            if args.videos:
                videos(env, root, design, summary, args.videos)
                return
            result = replay(env, programs, summary, rows, work=args.work)
        if args.output:
            with args.output.open("x") as stream:
                json.dump(
                    {**result, "checksum": logs.digest(result)}, stream, indent=2, allow_nan=False
                )
                stream.write("\n")
        print(verify(summary, rows, result))


if __name__ == "__main__":
    main()
