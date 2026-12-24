"""Measure CPU ticks of original assembly programs on selected, recorded training inputs."""

import argparse
from collections import Counter
from pathlib import Path

from discovery import runtime, sensors
from discovery.design import check
from evaluator import sandbox, simulator
from experiments import records
from search import logs
from study import register

from . import journal, plan, replay, tables

DESIGN = plan.HERE / "RUNTIME_RU.md"
FROZEN = journal.RECEIPTS / "runtime.json"
OUT = plan.HERE / "runtime.json"


def choose(rows):
    """The first abrupt loss and first ordinary finish, even if they share a program."""
    groups = {}
    seen = set()
    for row in rows:
        check(row["task"] == "assembly" and row["stage"] in ("prefix", "fork"), "training only")
        if row["worker_error"] == "CandidateExited":
            kind = "lost"
        elif row["outcome"] not in sensors.FAULTS:
            kind = "completed"
        else:
            continue
        key = (row["repeat"], row["version"], kind)
        if key in groups and groups[key]["index"] < row["index"]:
            continue
        picked = {
            k: row[k]
            for k in (
                "repeat",
                "stage",
                "version",
                "index",
                "seed",
                "record",
                "outcome",
                "policy",
                "steps",
                "policy_seconds",
                "worker_error",
            )
        }
        groups[key] = {"group": kind, **picked}
    for row in groups.values():
        if row["record"] not in seen:
            seen.add(row["record"])
            yield row


def select(root):
    seal = journal.receipt(root, "fork")
    rows = [
        item
        for i in journal.REPEATS
        for stage in ("prefix", "fork")
        for item in tables.assignments(root, i, "assembly", stage)
    ]
    return {
        "fork": seal,
        "plan": records.file_hash(DESIGN),
        "code": records.file_hash(Path(__file__)),
        "observer": records.file_hash(Path(runtime.__file__)),
        "cpu_limit": sandbox.CPU_SECONDS,
        "attempts": len(rows),
        "lost": sum(row["worker_error"] == "CandidateExited" for row in rows),
        "jobs": list(choose(rows)),
    }


def jobs(root, data):
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        chosen = [j for j in data["jobs"] if j["repeat"] == i]
        sources = replay.sources(base, "assembly", chosen)
        for job in chosen:
            path = journal.episode_path(base, job["stage"], "assembly", job["policy"], job["seed"])
            yield path, sources[job["version"]], job


def compare(cases, results):
    runtime.verify(cases, results, sample=True)
    stats = {}
    for kind in ("lost", "completed"):
        group = [r for r in results if r["group"] == kind]
        ticks = [r["ticks"][-1] / r["ticks_per_s"] for r in group]
        stats[kind] = {
            "n": len(group),
            "status": dict(Counter(r["status"] for r in group)),
            "last_cpu_min": min(ticks, default=None),
            "last_cpu_max": max(ticks, default=None),
            "exits_near_limit": sum(
                r["status"] == "exit"
                and abs(r["ticks"][-1] - sandbox.CPU_SECONDS * r["ticks_per_s"])
                <= 0.1 * r["ticks_per_s"]
                for r in group
            ),
        }
    for r in results:
        check(r["status"] != "one_more_reply" or r["group"] == "lost", "extra observation")
        check(r["status"] != "finished" or r["group"] == "completed", "ordinary finish")
    return stats


def measure(root, work, cases, identity):
    tag = logs.digest(identity)
    work.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        binding = work / "inputs.json"
        if not binding.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "empty check directory")
            logs.write(binding, identity)
        check(logs.read(binding) == identity, "same measurements")
        with records.ActiveTimer(work) as timer:
            env = simulator.make_env(simulator.ASSEMBLY, False)
            rows = []
            try:
                for i, (path, source, job) in enumerate(cases, 1):
                    marker = work / (job["record"] + ".json")
                    if not marker.exists():
                        original = logs.read(path)
                        check(logs.digest(original) == job["record"], "original input")
                        base = journal.folder(root, job["repeat"])
                        sample = runtime.replay(
                            env, base / "frames/assembly", source, original["result"], sample=True
                        )
                        logs.write(marker, {"context": tag, "case": {**job, **sample}})
                    packet = logs.read(marker)
                    check(packet["context"] == tag, "same checkpoint")
                    row = packet["case"]
                    rows.append(row)
                    timer.checkpoint()
                    cpu = row["ticks"][-1] / row["ticks_per_s"]
                    print(i, "/", len(cases), row["version"], row["status"], cpu, flush=True)
            finally:
                env.close()
    return {
        **identity,
        "timing": logs.read(work / "timing.json"),
        "cases": rows,
        "summary": compare(cases, rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--work", type=Path)
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = select(args.root)
    if args.freeze:
        check(not FROZEN.exists(), "new runtime sample")
        check(
            not any(
                (journal.folder(args.root, i) / "validation").exists() for i in journal.REPEATS
            ),
            "before any selection starts",
        )
        logs.write(FROZEN, data)
    check(data == logs.read(FROZEN), "same training sample")
    print("Selected", len(data["jobs"]), "cases from", data["attempts"], "training assignments")
    if args.freeze:
        return
    identity = {"training": logs.digest(data), "test": journal.receipt(args.root)}
    cases = list(jobs(args.root, data))
    if args.work:
        register.publication(journal.RECEIPTS / "test.json")
        check(not args.output.exists(), "new timing sample")
        logs.write(args.output, measure(args.root, args.work, cases, identity))
    result = logs.read(args.output)
    replay.timer_ok(result["timing"])
    check(all(result[key] == value for key, value in identity.items()), "study identity")
    check(result["summary"] == compare(cases, result["cases"]), "all timing comparisons")
    print(result["summary"])


if __name__ == "__main__":
    main()
