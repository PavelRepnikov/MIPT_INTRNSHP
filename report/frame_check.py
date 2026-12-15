"""Test one command on archived development frames, with no simulator, model or scoring.

The CLI is single-threaded. Only the normal isolated worker receives executable source.
The simulated episode loop is replaced locally by a single sensor message.
"""

import argparse
import hashlib
import tarfile
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evaluator import policy, protocol, rollout, sandbox, vision
from evaluator import simulator as sim
from search import evaluation, logs
from study import design, register

from .diagnostics import _csv

# First two development layouts, plus the first one without a target estimate.
# In the historical ToolHang panel all frame targets are present.
PROBES = {
    sim.PEG: ("peg-mechanism", "peg", (0, 1, 4)),
    sim.PROCEDURAL: ("object-discovery", "piece", (0, 1, 5)),
    sim.TOOLHANG: ("object-discovery", "frame", (0, 1)),
}
PILOTS = design.PROJECT / "experiments" / "results" / "discovery"


def load_frames(task):
    archive, obj, seeds = PROBES[task]
    found = {}
    with tarfile.open(PILOTS / f"{archive}.tar.xz", "r|xz") as stream:
        wanted = {f"panels/{task}/starts/{seed}.bin": seed for seed in seeds}
        for member in stream:
            if member.name not in wanted:
                continue
            if not member.isfile() or member.size != protocol.frame_size(False) + 96:
                raise ValueError("Invalid public frame")
            data = stream.extractfile(member).read()
            seed = wanted[member.name]
            if seed in found or data[:32] != hashlib.sha256(data[32:]).digest():
                raise ValueError("Duplicate or corrupt public frame")
            public = data[96:]  # Strip file checksum and private reset digest.
            obs = protocol.decode(public, False)
            fit = vision.landmarks(obs, obj)
            if fit is None or (fit["target"] is None) != (seed not in seeds[:2]):
                raise ValueError("Different availability of the visible target")
            found[seed] = (obs, hashlib.sha256(public).hexdigest())
    if set(found) != set(seeds):
        raise ValueError("Missing pilot frame")
    return {seed: found[seed] for seed in seeds}


def _first(frame, worker, *, policy_timeout_s, **_):
    """Use the original sensor pipe, timeout, action validator and exception vocabulary."""
    started = time.monotonic()
    try:
        with rollout._deadline(policy_timeout_s):
            action = worker(frame.observation)
    except rollout.EvaluationError:
        raise
    except rollout._Deadline:
        return "policy_timeout", None
    except (sandbox.CandidateException, sandbox.CandidateMemoryLimit, sandbox.CandidateExited) as e:
        return "policy_error", type(e).__name__
    if time.monotonic() - started > policy_timeout_s:
        return "policy_timeout", None
    try:
        policy.validate_action(action)
    except (TypeError, ValueError, OverflowError):
        return "invalid_action", None
    return "valid", None


def command(task, source, obs):
    frame = SimpleNamespace(spec=SimpleNamespace(id=task), observation=obs)
    fault = {}
    with patch.object(sandbox, "run_episode", _first):
        outcome, error = sandbox.run_candidate(
            frame, source, seed=0, policy_timeout_s=evaluation.TIMEOUT, phases=[], diagnostics=fault
        )
    return {
        "outcome": outcome,
        "exception": fault.get("exception", error),
        "line": fault.get("line"),
    }


def proposals(root, plan):
    """First complete eight-scene batch for each task and source in original job order."""
    seen = set()
    for job in design.jobs(plan):
        for slot in range(1, job.slots + 1):
            folder = logs.folder(root / "search" / job.key, slot)
            row = logs.read(folder / "decision.json")
            if row["status"] not in ("evaluated", "failed"):
                continue
            key = job.task, row["policy"]
            if key in seen:
                continue
            source = sandbox.load_source(folder / "program.py")
            if sandbox.identifier(source) != row["policy"] or [
                t["seed"] for t in row["trials"]
            ] != list(job.scenes):
                raise ValueError("Mismatched policy or search panel")
            seen.add(key)
            yield job, row, source


def compare(task, row, results):
    """Distinguish a general warning from the same first-command exception site."""
    actual = [t["feedback"] for t in row["trials"]]
    faults = [t for t in actual if t["outcome"] in evaluation.ERRORS]
    zero = [t for t in faults if t["steps"] == 0]
    sites = {
        (t["fault"]["exception"], t["fault"]["line"])
        for t in zero
        if t.get("fault", {}).get("line")
    }
    scenes = PROBES[task][2]
    for name, pair in [("first_two", scenes[:2]), ("missing_target", (scenes[0], scenes[-1]))]:
        if name == "missing_target" and len(scenes) == 2:
            continue
        warnings = [results[s] for s in pair if results[s]["outcome"] != "valid"]
        yield {
            "task": task,
            "policy": row["policy"],
            "rule": name,
            "frames": " ".join(map(str, pair)),
            "seconds": sum(results[s]["seconds"] for s in pair),
            "warn": bool(warnings),
            "two_warnings": len(warnings) == 2,
            "same_site": any((w["exception"], w["line"]) in sites for w in warnings),
            "search_errors": len(faults),
            "search_first_errors": len(zero),
            "all_error": len(faults) == len(actual),
            "search_wins": row["successes"],
        }


def summary(items):
    flagged = [r for r in items if r["warn"]]
    counts = {
        "programs": len(items),
        "warnings": len(flagged),
        "same_site": sum(r["same_site"] for r in flagged),
        "warned_without_errors": sum(not r["search_errors"] for r in flagged),
        "search_wins_at_risk": sum(r["search_wins"] for r in flagged),
        "seconds": round(sum(r["seconds"] for r in items), 3),
    }
    for key in ("search_first_errors", "search_errors", "all_error", "search_wins"):
        counts[key + "_programs"] = sum(bool(r[key]) for r in items)
        counts["warned_" + key + "_programs"] = sum(bool(r[key]) for r in flagged)
    return counts


def measure(job, row, source, frames, previous):
    attempts = []
    for seed, (obs, digest) in frames.items():
        if seed in job.scenes:
            raise ValueError("Development frame used in main search")
        key = {
            "job": job.key,
            "slot": row["slot"],
            "policy": row["policy"],
            "frame": seed,
            "sha256": digest,
        }
        if previous is None:
            start = time.monotonic()
            result = command(job.task, source, obs)
            attempt = {**key, **result, "seconds": time.monotonic() - start}
        else:
            attempt = next(previous, None)
            if not attempt or any(attempt[k] != v for k, v in key.items()):
                raise ValueError("Incomplete or reordered probe archive")
        if attempt["outcome"] not in ("valid", *evaluation.ERRORS) or not 0 < attempt[
            "seconds"
        ] < float("inf"):
            raise ValueError("Malformed probe result")
        attempts.append(attempt)
    return attempts


def export(root, directory, verify):
    plan = design.main_plan()
    bound = {"search": logs.read(root / "search" / "seal.json"), "probes": logs.digest(PROBES)}
    if logs.read(root / "manifest.json")["identity"]["plan"] != plan:
        raise ValueError("Use the audited main search")
    frames = {t: load_frames(t) for t in design.TASKS}
    receipt = directory / "commands.json"
    previous = None
    if verify:
        saved = logs.read(receipt)
        if any(saved[k] != v for k, v in bound.items()):
            raise ValueError("Different survey or frame selection")
        previous = iter(saved["commands"])
    else:
        directory.mkdir(parents=True, exist_ok=False)
    results, rows = [], []
    for i, (job, row, source) in enumerate(proposals(root, plan), 1):
        batch = measure(job, row, source, frames[job.task], previous)
        results.extend(batch)
        checks = {a["frame"]: a for a in batch}
        rows.extend(
            {"job": job.key, "slot": row["slot"], **r} for r in compare(job.task, row, checks)
        )
        if not verify and i % 100 == 0:
            print(i, "sources", len(results), "first commands", flush=True)
    if previous is not None and len(results) != len(saved["commands"]):
        raise ValueError("Extra command record")
    if not verify:
        logs.write(receipt, {**bound, "commands": results})
    summaries = []
    for task, rule in sorted({(r["task"], r["rule"]) for r in rows}):
        part = [r for r in rows if r["task"] == task and r["rule"] == rule]
        summaries.append({"task": task, "rule": rule, **summary(part)})
    return rows, summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--root", type=Path, default=register.ROOT)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Recompute from the saved first commands without policy execution",
    )
    args = parser.parse_args()
    rows, totals = export(args.root, args.directory, args.verify)
    for name, items in (("comparisons", rows), ("summary", totals)):
        path = args.directory / f"{name}.csv"
        if args.verify:
            with tempfile.TemporaryDirectory() as work:
                tmp = Path(work) / path.name
                _csv(tmp, items)
                if tmp.read_bytes() != path.read_bytes():
                    raise ValueError(f"Different table in {name}")
        else:
            _csv(path, items)
    print("Source and rule pairs", len(rows), "task summaries", len(totals))


if __name__ == "__main__":
    main()
