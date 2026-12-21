"""Replay all unique action streams and re-execute the registered diagnostic subset."""

import argparse
import hashlib
import json
import lzma
import math
import multiprocessing
import re
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from discovery import closed_loop, collect, physics, program
from discovery.design import STAGES, check
from evaluator import sandbox
from experiments import records
from report.evidence import _PRIVATE
from search import logs

from . import check as independent
from . import journal, plan, publish, tables

OUT = plan.HERE / "replay"
SCOPE = plan.HERE / "REPLAY_RU.md"
MODES = ("physics", "policy")


def schedule(trials, cited, mode):
    """Deduplicate by original evidence, also retaining all shared test assignments."""
    check(mode in MODES, "replay mode")
    jobs = {}
    absent = 0
    for t in trials:
        version = t["version"]
        primary = t["stage"] == "test"
        pair = (
            not primary
            and (t["repeat"], version.partition(".")[0]) in cited
            and version.endswith((".0", ".1"))
        )
        if mode == "policy" and not (primary or pair or t["outcome"] == "success"):
            continue
        if t["outcome"] == "interrupted":
            absent += 1
            continue
        check(
            t["stage"] in STAGES
            and t["task"] in plan.SPEC.tasks
            and t["repeat"] in journal.REPEATS
            and re.fullmatch(r"[a-f0-9]{64}", t["record"])
            and re.fullmatch(r"candidate:[a-f0-9]{64}", t["policy"]),
            "eligible simulation record",
        )
        row = {
            k: t[k]
            for k in (
                "repeat",
                "stage",
                "task",
                "index",
                "seed",
                "policy",
                "record",
                "outcome",
                "steps",
            )
        }
        job = jobs.setdefault(
            t["record"], {**row, "version": version, "primary": "", "paired": False}
        )
        check(all(job[k] == v for k, v in row.items()), "consistent reuse")
        if primary:
            check(
                t["arm"] in plan.SPEC.arms and t["arm"] not in job["primary"].split(),
                "test assignment",
            )
            job["primary"] = (job["primary"] + " " + t["arm"]).strip()
        job["paired"] |= pair
    return list(jobs.values()), absent


def inputs(root, mode):
    independent.verify()
    records_in = tables.trials(root)
    check(
        publish.csv_bytes(records_in) == (publish.OUT / "trials.csv").read_bytes(),
        "same raw ledger",
    )
    cited = {
        (i, name)
        for i in journal.REPEATS
        for task in plan.SPEC.tasks
        for name, row in journal.stage(journal.folder(root, i), "fork", task)["data"][
            "rows"
        ].items()
        if row["reuse"]["status"] == "paired"
    }
    jobs, absent = schedule(records_in, cited, mode)
    groups = {}
    for stage in STAGES:
        for task in plan.SPEC.tasks:
            part = [j for j in jobs if j["stage"] == stage and j["task"] == task]
            commands = sum(j["steps"] for j in part)
            groups[stage + "/" + task] = {
                "records": len(part),
                "commands": commands,
                "states": len(part) + commands,
                "success": sum(j["outcome"] == "success" for j in part),
                "test_assignments": sum(len(j["primary"].split()) for j in part),
                "paired": sum(j["paired"] for j in part),
                "jobs": logs.digest(part),
            }
    identity = {
        "mode": mode,
        "test": journal.receipt(root),
        "trials": records.file_hash(publish.OUT / "trials.csv"),
        "plan": records.file_hash(SCOPE),
        "evaluator": logs.code_hash(),
        "verification": {
            path.name: records.file_hash(path)
            for path in map(Path, (__file__, closed_loop.__file__, physics.__file__))
        },
        "missing_assignments": absent,
        "groups": groups,
    }
    return jobs, identity


def sources(base, task, jobs):
    rows = journal.proposals(base, task)
    local = {}
    for job in jobs:
        version = job["version"]
        if version not in local:
            family, v = version.split(".")
            local[version] = program.bind(rows[family]["text"], int(v))
        check(sandbox.identifier(local[version]) == job["policy"], "unmodified model bytes")
    return local


def policy_group(base, work, jobs, task, workers, timer, tag):
    def marker(job):
        return work / (job["record"] + ".json")

    needed = [job for job in jobs if not marker(job).exists()]
    if not needed:
        return
    local = sources(base, task, needed)
    queue = iter(needed)
    count = len(jobs) - len(needed)
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=collect.initialize,
        initargs=(task,),
    ) as pool:
        pending = {}
        while True:
            while len(pending) < workers and not (work / "PAUSE").exists():
                job = next(queue, None)
                if job is None:
                    break
                pending[
                    pool.submit(
                        closed_loop.execute, base, job, local[job["version"]], marker(job), tag
                    )
                ] = job
            if not pending:
                break
            for future in wait(pending, return_when=FIRST_COMPLETED)[0]:
                job = pending.pop(future)
                future.result()
                if "new" in logs.read(marker(job))["case"]:
                    print(
                        "Changed",
                        job["repeat"],
                        job["record"],
                        job["version"],
                        job["index"],
                        flush=True,
                    )
                count += 1
                if count % 32 == 0 or count == len(jobs):
                    timer.checkpoint()
                    print(task, count, "/", len(jobs), "re-executed", flush=True)
    if count < len(jobs):
        raise collect.Paused("Execution paused between episodes")


def run(root, work, jobs, identity, workers):
    work.mkdir(parents=True, exist_ok=True)
    tag = logs.digest(identity)
    mode = identity["mode"]
    executor = physics.run_group if mode == "physics" else policy_group
    with logs.locked(work):
        binding = work / "inputs.json"
        if not binding.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "empty check directory")
            logs.write(binding, identity)
        check(logs.read(binding) == identity, "same verifier and episodes")
        with records.ActiveTimer(work) as timer:
            for i in journal.REPEATS:
                for task in plan.SPEC.tasks:
                    part = [j for j in jobs if j["task"] == task and j["repeat"] == i]
                    print(mode, "repeat", i, task, len(part), flush=True)
                    executor(journal.folder(root, i), work, part, task, workers, timer, tag)
        finished = {"timing": logs.read(work / "timing.json"), "cases": {}}
        for job in jobs:
            packet = logs.read(work / (job["record"] + ".json"))
            check(packet["context"] == tag, "same checkpoint")
            if mode == "physics":
                check(packet["verified"] == job, "verified original commands")
            else:
                finished["cases"][job["record"]] = packet["case"]
        return finished


def timer_ok(data):
    check(
        not data["running"] and math.isfinite(data["active_s"]) and data["active_s"] > 0,
        "closed replay timer",
    )


def compress(raw):
    data = json.dumps(raw, allow_nan=False, separators=(",", ":")).encode()
    check(len(data) <= (256 << 20) and not _PRIVATE.search(data), "public repeat records")
    return lzma.compress(data, preset=4)


def decode(blob):
    stream = lzma.LZMADecompressor(memlimit=64 << 20)
    raw = stream.decompress(blob, (256 << 20) + 1)
    check(
        stream.eof and not stream.unused_data and len(raw) <= (256 << 20), "bounded repeat archive"
    )
    return json.loads(raw)


def policy_report(root, jobs, identity, blob):
    raw = decode(blob)
    check(set(raw["cases"]) == {j["record"] for j in jobs}, "all program replays")
    timer_ok(raw["timing"])
    rows = [
        closed_loop.inspect(journal.folder(root, j["repeat"]), j, raw["cases"][j["record"]])
        for j in jobs
    ]
    csv_data = publish.csv_bytes(rows) if rows else b""
    return {
        **identity,
        "timing": raw["timing"],
        "all": closed_loop.summary(rows),
        "primary": closed_loop.summary([r for r in rows if r["primary"]]),
        "wins": closed_loop.summary([r for r in rows if r["outcome"] == "success"]),
        "paired": closed_loop.summary([r for r in rows if r["paired"]]),
        "compressed_sha256": hashlib.sha256(blob).hexdigest(),
        "table_sha256": hashlib.sha256(csv_data).hexdigest(),
    }, csv_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    command = parser.add_mutually_exclusive_group(required=True)
    command.add_argument("--work", type=Path)
    command.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    jobs, identity = inputs(args.root, args.mode)
    print(
        "Selected", len(jobs), "records and", sum(j["steps"] for j in jobs), "actions", flush=True
    )
    path = args.output / (args.mode + ".json")
    if args.work:
        check(not path.exists(), "write a new verification receipt")
        args.output.mkdir(parents=True, exist_ok=True)
        finished = run(args.root, args.work, jobs, identity, args.workers)
        if args.mode == "physics":
            timer_ok(finished["timing"])
            logs.write(path, {**identity, "timing": finished["timing"]})
        else:
            blob = compress(finished)
            report, csv_data = policy_report(args.root, jobs, identity, blob)
            for ext, raw in ((".json.xz", blob), (".csv", csv_data)):
                target = path.with_suffix(ext)
                if not target.exists():
                    target.write_bytes(raw)
                check(target.read_bytes() == raw, "same program replay data")
            logs.write(path, report)
    report = logs.read(path)
    if args.mode == "physics":
        timer_ok(report.pop("timing"))
        check(report == identity, "actions covered")
    else:
        expected, csv_data = policy_report(
            args.root, jobs, identity, path.with_suffix(".json.xz").read_bytes()
        )
        check(
            report == expected and csv_data == path.with_suffix(".csv").read_bytes(),
            "program rerun coverage",
        )
        print(report["all"])
    print("Verified", args.mode)


if __name__ == "__main__":
    main()
