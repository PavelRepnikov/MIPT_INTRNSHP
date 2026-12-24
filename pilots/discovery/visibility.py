"""Reconstruct overwritten model-defined signals on the pre-existing camera sample."""

import argparse
import hashlib
import json
import lzma
import math
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from experiments import records
from search import logs
from study import register

from . import check, collect, execution, instruments, program, readings
from . import design as d

PLAN = d.HERE / "TRACE_CHECK.md"
OUT = d.HERE / "visibility.json"
RAW = d.HERE / "evidence" / "signals.json.xz"


def identity():
    files = (
        "_mark.py",
        "execution.py",
        "instruments.py",
        "telemetry.py",
        "movies.py",
        "readings.py",
        "visibility.py",
    )
    return {
        "test": logs.digest(logs.read(d.RECEIPTS["test"])),
        "plan": records.file_hash(PLAN),
        "sample": records.file_hash(readings.OUT),
        "inputs": {p: records.file_hash(d.HERE / p) for p in files},
    }


def schedule(root):
    check.verify()
    data = logs.read(readings.OUT)
    d.check(data["test"] == identity()["test"], "same held-out assessment")
    jobs = {}
    for task in d.TASKS:
        work = list(readings.jobs(root, task))
        readings.verify(work, data["cases"][task])
        jobs[task] = []
        for (path, raw, job), camera in zip(work, data["cases"][task], strict=True):
            version = {"name": job["id"], "v": int(job["id"].split(".")[-1])}
            header = program.HEADER.format(v=version["v"]).encode()
            text = raw[len(header) :].decode()
            d.check(raw == program.bind(text, version["v"]), "original observer source")
            binding = {"job": job, "trial": job["record"]}
            jobs[task].append((path, text, version, binding, camera))
    return jobs


def collect_cases(root, work, jobs, workers):
    work.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        binding = work / "inputs.json"
        if not binding.exists():
            d.check({p.name for p in work.iterdir()} == {".lock"}, "unused checkpoint directory")
            logs.write(binding, identity())
        d.check(logs.read(binding) == identity(), "same audit on resume")
        output = []
        for task, group in jobs.items():
            with ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=collect.initialize,
                initargs=(task,),
            ) as pool:
                for i in range(0, len(group), workers):
                    if (work / "PAUSE").exists():
                        raise collect.Paused("Signal replay paused between episodes")
                    batch = []
                    for path, text, version, base, _ in group[i : i + workers]:
                        dest = work / (version["name"] + ".json")
                        future = None
                        if not dest.exists():
                            if not base["job"]["steps"]:
                                logs.write(
                                    dest, {**base, "seconds": 0, "status": "empty", "stream": []}
                                )
                            else:
                                future = pool.submit(
                                    execution.reading,
                                    work,
                                    path,
                                    text,
                                    version,
                                    base,
                                    root / "frames" / task,
                                    task,
                                    True,
                                )
                        batch.append((dest, future))
                    for dest, future in batch:
                        if future:
                            future.result()
                        row = logs.read(dest)
                        print(dest.stem, row["status"], len(row["stream"]), flush=True)
                        output.append(row)
        return output


def losses(stream):
    """Count captured writes. A tag can be overwritten on one step but kept on another."""
    tags = set()
    kept = set()
    written = 0
    replaced = 0
    clipped = 0
    for _, _, count, entries in stream:
        written += len(entries)
        replaced += max(len(entries) - 1, 0)
        clipped += count > 4
        tags.update(r[1] for r in entries)
        if entries:
            kept.add(entries[-1][1])
    return {
        "written": written,
        "replaced": replaced,
        "clipped_steps": clipped,
        "tags": len(tags),
        "missing": sorted(tags - kept),
    }


def analyze(sample, row):
    path, text, version, base, camera = sample
    d.check(all(row[k] == v for k, v in base.items()), "same sampled trial")
    d.check(math.isfinite(row["seconds"]) and row["seconds"] >= 0, "clock")
    packet = logs.read(path)
    d.check(logs.digest(packet) == base["trial"], "unaltered original trial")
    result = packet["result"]
    notes = result["notes"]
    n = len(result["episode"]["actions"])
    stream = row["stream"]
    status = row["status"]
    original = notes is not None and notes["status"] == "matched"
    if not n:
        d.check(status == "empty" and stream == [], "empty trial")
    else:
        marked = execution.instrument(text, version["v"], signals=True)
        instruments.verify(row, result, marked, text)
    compared = bool(stream) and camera["status"] == "matched"
    if compared:
        d.check(camera["calls"] == list(instruments.calls(stream)), "independent camera replay")
    usable = bool(stream) and original
    return {
        "id": version["name"],
        "index": camera["index"],
        "record": base["trial"],
        "steps": n,
        "status": status,
        "original": original,
        "camera_compared": compared,
        "usable": usable,
        "seconds": row["seconds"],
        **({"counts": losses(stream), "report": instruments.public(stream)} if usable else {}),
    }


def summary(cases):
    usable = [c["counts"] for c in cases if c["usable"]]
    return {
        "sample": len(cases),
        "empty": sum(c["steps"] == 0 for c in cases),
        "executed": sum(c["steps"] > 0 for c in cases),
        "actions": sum(c["steps"] for c in cases),
        "matched": sum(c["status"] == "matched" for c in cases),
        "camera_compared": sum(c["camera_compared"] for c in cases),
        "usable": len(usable),
        "unverified": sum(c["steps"] > 0 and not c["usable"] for c in cases),
        "multiple": sum(r["replaced"] > 0 for r in usable),
        "lost_tag": sum(bool(r["missing"]) for r in usable),
        "clipped": sum(r["clipped_steps"] > 0 for r in usable),
        "tag_pairs": sum(r["tags"] for r in usable),
        "missing_pairs": sum(len(r["missing"]) for r in usable),
        "writes": sum(r["written"] for r in usable),
        "replaced": sum(r["replaced"] for r in usable),
        "worker_s": round(sum(c["seconds"] for c in cases), 3),
    }


def audit(jobs, rows):
    groups = {}
    d.check(len(rows) == sum(map(len, jobs.values())), "exact sample size")
    it = iter(rows)
    for task, samples in jobs.items():
        groups[task] = [analyze(sample, next(it)) for sample in samples]
    return {
        **identity(),
        "summary": summary([r for group in groups.values() for r in group]),
        "by_task": {k: summary(v) for k, v in groups.items()},
        "cases": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Recount the published streams offline")
    mode.add_argument("--work", type=Path, help="Replay into a fresh or matching checkpoint folder")
    parser.add_argument(
        "--publish", action="store_true", help="Create the first release after replay"
    )
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    if args.publish:
        d.check(args.work is not None and not OUT.exists() and not RAW.exists(), "new publication")
        register.publication(PLAN)
    jobs = schedule(args.root)
    if args.verify:
        original = logs.read(OUT)
        digest = original.pop("sha256")
        d.check(records.file_hash(RAW) == digest, "raw signals file")
        data = audit(jobs, json.loads(lzma.decompress(RAW.read_bytes())))
        d.check(data == original, "published measurement audit")
    else:
        rows = collect_cases(args.root, args.work, jobs, args.workers)
        data = audit(jobs, rows)
        if args.publish:
            packed = lzma.compress(
                json.dumps(rows, allow_nan=False, separators=(",", ":")).encode()
            )
            with RAW.open("xb") as file:
                file.write(packed)
            logs.write(OUT, {**data, "sha256": hashlib.sha256(packed).hexdigest()})
    print(json.dumps(data["by_task"], indent=2))
    print(data["summary"])


if __name__ == "__main__":
    main()
