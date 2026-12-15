"""Independently execute each distinct stage, task, source and recorded layout once.

A scheduled comparison checks every scored record of the same input. It never writes
to a scored directory. Only a source that matches the original hash reaches a worker.
"""

import argparse
import json
import lzma
import multiprocessing as mp
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import batched
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from search.resets import MAX_ROUNDED_CHANNELS, MatchedStarts
from study import design, register, rehearsal, workflow

from . import repeatability
from .replay import fingerprint

WIDTH = 8
_env = None


def source_path(root, stage, path):
    if stage == "search":
        return path.with_name("program.py")
    task, seed, method = path.relative_to(root / stage).parts[:3]
    job = f"{task}/{seed}/{method}"
    panel = logs.read(root / stage / job / "panel.json")
    if stage == "validation":
        panel = next(p for p in panel["curve"] if p["checkpoint"] == int(path.parent.name))
    return workflow.program_path(root, job, panel["slot"])


def validate(record, key):
    stage, task, policy, seed = key
    episode = record["episode"]
    if (
        (episode["task"], record["policy"], episode["seed"]) != (task, policy, seed)
        or ("diagnosis" in record) != (stage == "search")
        or len(episode["state_hashes"]) != len(episode["actions"]) + 1
        or record["success"] != (episode["outcome"] == "success")
    ):
        raise ValueError("Incompatible execution record")


def compact(key, first, fresh):
    validate(first, key)
    validate(fresh, key)
    digest = fingerprint(fresh)
    return {
        "input": list(key),
        "fingerprint": digest,
        "rounded_channels": fresh["capture"]["rounded_channels"],
        "trial": None if digest == fingerprint(first) else fresh,
    }


def expand(key, saved, first):
    if saved["input"] != list(key) or not 0 <= saved["rounded_channels"] <= MAX_ROUNDED_CHANNELS:
        raise ValueError("Mismatched or misordered verification")
    record = first if saved["trial"] is None else saved["trial"]
    validate(record, key)
    if saved["fingerprint"] != fingerprint(record):
        raise ValueError("Fingerprint differs from replay or reference")
    return record


def execute(root, key, path, output):
    global _env
    stage, task, policy, seed = key
    base = root / stage / task
    source = sandbox.load_source(source_path(root, stage, path))
    if sandbox.identifier(source) != policy:
        raise ValueError("Different source")
    first = logs.read(path)
    validate(first, key)
    if _env is None:
        _env = MatchedStarts(sim.make_env(task, False), base, replay=True)
    if _env.path != base / "starts":
        raise ValueError("A replica pool cannot cross stage or task")
    item = evaluation.evaluate(
        _env,
        source,
        seed,
        diagnose=stage == "search",
        camera=stage == "search" and task == sim.PEG,
        entry=stage == "search" and task == sim.PEG,
    )
    if output.exists():
        raise FileExistsError(output)
    logs.write(output, compact(key, first, item))


def groups(root, plan, counts):
    for stage in workflow.STAGES:
        cat = repeatability.catalogue(root, plan, stage)
        if sum(map(len, cat.values())) != counts[stage]["episodes"]:
            raise ValueError("Incomplete coverage")
        for task in design.TASKS:
            yield stage, task, [(k, v) for k, v in cat.items() if k[1] == task]


def collect(root, identity, cache):
    cache.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        manifest = cache / "manifest.json"
        if not manifest.exists():
            if any(cache.glob("*/*.json")):
                raise ValueError("Missing replay manifest")
            logs.write(manifest, identity)
        if logs.read(manifest) != identity:
            raise ValueError("This cache is for a different replay")
        with records.ActiveTimer(cache) as timer:
            for stage, task, items in groups(root, identity["plan"], identity["counts"]):
                directory = cache / stage
                directory.mkdir(exist_ok=True)
                unfinished = []
                for key, paths in items:
                    file = directory / f"{logs.digest(key)}.json"
                    if file.exists():
                        if logs.read(file)["input"] != list(key):
                            raise ValueError("Wrong saved verification")
                    else:
                        unfinished.append((key, paths[0], file))
                if not unfinished:
                    continue
                total = len(items)
                n = total - len(unfinished)
                print(stage, task, f"{n}/{total}", flush=True)
                with ProcessPoolExecutor(
                    max_workers=WIDTH, mp_context=mp.get_context("spawn")
                ) as workers:
                    for part in batched(unfinished, WIDTH * 8):
                        future = [workers.submit(execute, root, *args) for args in part]
                        for item in future:
                            item.result()
                        n += len(part)
                        timer.checkpoint()
                        print(stage, task, f"{n}/{total}", flush=True)


def assess(root, key, paths, saved, totals, mismatches):
    first = logs.read(paths[0])
    measured = expand(key, saved, first)
    if sandbox.identifier(sandbox.load_source(source_path(root, key[0], paths[0]))) != key[2]:
        raise ValueError("Wrong replica policy")
    totals.update(
        inputs=1,
        replayed_actions=len(measured["episode"]["actions"]),
        replayed_successes=int(measured["success"]),
        rounded_resets=int(saved["rounded_channels"] > 0),
    )
    different = False
    for i, path in enumerate(paths):
        ref = first if not i else logs.read(path)
        validate(ref, key)
        label = repeatability.compare(ref, measured)
        totals.update(
            records=1,
            actions=len(ref["episode"]["actions"]),
            state_hashes=len(ref["episode"]["state_hashes"]),
            native=int(ref["success"]),
        )
        totals[label] += 1
        if label == "exact":
            continue
        different = True
        changed = ref["success"] != measured["success"]
        totals["native_changed"] += int(changed)
        mismatches.append(
            {
                "record": str(path.relative_to(root)),
                "classification": label,
                "original_steps": len(ref["episode"]["actions"]),
                "replay_steps": len(measured["episode"]["actions"]),
                "original_outcome": ref["episode"]["outcome"],
                "replay_outcome": measured["episode"]["outcome"],
                "native_changed": changed,
            }
        )
    totals["inputs_with_differences"] += int(different)


def report(root, identity, release, *, cache=None):
    """Check all records. Store full new traces only when they differ from the first record."""
    verify = cache is None
    if not verify:
        if logs.read(cache / "manifest.json") != identity:
            raise ValueError("Cache identity mismatch")
        release.mkdir(parents=True, exist_ok=False)
    timer = logs.read((release if verify else cache) / "timing.json")
    if timer["running"]:
        raise ValueError("Unclosed timer")
    totals, rows, mismatches = Counter(), [], []
    path = release / "fingerprints.jsonl.xz"
    with lzma.open(path, "rt" if verify else "xt", **({} if verify else {"preset": 3})) as stream:
        for stage, task, items in groups(root, identity["plan"], identity["counts"]):
            sub = Counter()
            for key, paths in items:
                if verify:
                    saved = json.loads(next(stream))
                else:
                    saved = logs.read(cache / stage / f"{logs.digest(key)}.json")
                    stream.write(json.dumps(saved, separators=(",", ":"), allow_nan=False) + "\n")
                assess(root, key, paths, saved, sub, mismatches)
            rows.append({"stage": stage, "task": task, **sub})
            totals.update(sub)
        if verify and next(stream, None) is not None:
            raise ValueError("Unexpected extra verification")
    for stage, counts in identity["counts"].items():
        for name in ("episodes", "actions", "state_hashes", "native"):
            key = "records" if name == "episodes" else name
            if sum(row.get(key, 0) for row in rows if row["stage"] == stage) != counts.get(name, 0):
                raise ValueError(f"{stage} {name} mismatch")
    result = {
        "identity": identity,
        "timing": timer,
        "groups": rows,
        "totals": dict(totals),
        "compressed_sha256": records.file_hash(path),
        "mismatches": mismatches,
    }
    manifest = release / "summary.json"
    if verify:
        if logs.read(manifest) != result:
            raise ValueError("Changed replica totals or mismatch list")
    else:
        logs.write(release / "timing.json", timer)
        logs.write(manifest, result)
    print(dict(totals), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "export", "verify"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--registered", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    if (args.action == "export") != bool(args.output):
        parser.error("Use --output only for export")
    root = args.rehearsal or register.ROOT
    if any(p and p.resolve().is_relative_to(root.resolve()) for p in (args.output, args.path)):
        parser.error("Keep replica files outside the scored archive")
    if args.rehearsal and root.resolve() == register.ROOT.resolve():
        parser.error("Do not treat the study as a rehearsal")
    if not args.rehearsal:
        register.verify(history=True, runtime=args.action == "collect")
    plan = rehearsal.plan() if args.rehearsal else design.main_plan()
    original = logs.read(root / "manifest.json")["identity"]
    summary = json.loads((args.registered / "summary.json").read_text())
    if (
        original["plan"] != plan
        or summary["study"] != plan["id"]
        or any(
            logs.read(root / s / "seal.json") != summary["stages"][s]["seal"]
            for s in workflow.STAGES
        )
    ):
        raise ValueError("Require matching stage seals and registered results")
    identity = {
        "plan": plan,
        "seal": summary["stages"]["test"]["seal"],
        "workers": WIDTH,
        "counts": {s: summary["stages"][s]["counts"] for s in workflow.STAGES},
        "runner": records.file_hash(Path(__file__)),
    }
    if args.action == "collect":
        collect(root, identity, args.path)
    elif args.action == "export":
        report(root, identity, args.output, cache=args.path)
    else:
        report(root, identity, args.path)


if __name__ == "__main__":
    main()
