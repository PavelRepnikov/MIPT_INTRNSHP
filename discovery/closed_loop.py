"""Re-execute original DeepSeek source in isolation on the registered reset frames."""

import argparse
import hashlib
import json
import lzma
import math
import multiprocessing
import re
from concurrent.futures import ProcessPoolExecutor
from itertools import zip_longest
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs
from search.resets import MatchedStarts
from study import register

from . import check, collect, examples, export, registry, results, sensors
from . import design as d

PLAN = d.HERE / "CLOSED_LOOP.md"
RAW = d.HERE / "evidence" / "closed_loop.json.xz"
OUT = d.HERE / "closed_loop.json"
TABLE = results.DATA / "closed_loop.csv"
CLOCKS = ("elapsed_s", "policy_s")


def select(trials):
    """Include all primary test assignments and every pilot win. Deduplicate by record."""
    selected = {}
    for trial in trials:
        primary = trial["stage"] == "test" and trial["assignment"] in d.ARMS
        if not primary and trial["outcome"] != "success":
            continue
        row = {k: trial[k] for k in ("task", "stage", "version", "policy", "record", "outcome")}
        row.update({k: int(trial[k]) for k in ("index", "steps", "seed")})
        d.check(
            re.fullmatch(r"[a-f0-9]{64}", row["record"])
            and re.fullmatch(r"candidate:[a-f0-9]{64}", row["policy"])
            and row["stage"] in d.STAGES
            and row["task"] in d.TASKS,
            "recorded program",
        )
        job = selected.setdefault(row["record"], {**row, "primary": ""})
        d.check(all(job[k] == v for k, v in row.items()), "shared assignment")
        if primary:
            d.check(not job["primary"], "distinct primary choices for this pilot")
            job["primary"] = trial["assignment"]
    return list(selected.values())


def schedule():
    check.verify()
    registry.verify(history=False)
    jobs = select(examples.load())
    d.check(len(jobs) == 1062 and sum(j["steps"] for j in jobs) == 605777, "prespecified union")
    d.check(sum(j["outcome"] == "success" for j in jobs) == 62, "all successful records")
    journal = logs.read(results.DATA / "journal.json")
    plan = logs.read(d.LOCK)["plan"]
    for task in d.TASKS:
        for arm in d.ARMS:
            panel = [j for j in jobs if j["task"] == task and j["primary"] == arm]
            chosen = journal["decisions"]["validation"][task]["selected"][arm]
            d.check(
                sorted((j["index"], j["seed"], j["version"]) for j in panel)
                == [(i, s, chosen) for i, s in enumerate(plan["layouts"][task]["test"])],
                "exact primary selection and layouts",
            )
    return jobs


def context(jobs):
    return {
        "test": logs.digest(logs.read(d.RECEIPTS["test"])),
        "plan": records.file_hash(PLAN),
        "check": records.file_hash(Path(__file__)),
        "export": records.file_hash(d.HERE / "export.py"),
        "jobs": logs.digest(jobs),
    }


def original(root, job):
    path = collect.path_for(root / job["stage"] / job["task"], job["policy"], job["seed"])
    packet = logs.read(path)
    d.check(logs.digest(packet) == job["record"], "original episode")
    result = packet["result"]
    ep = result["episode"]
    d.check(
        ep["task"] == d.TASKS[job["task"]]
        and ep["seed"] == job["seed"]
        and result["policy"] == job["policy"]
        and ep["outcome"] == job["outcome"]
        and len(ep["actions"]) == job["steps"],
        "original episode binding",
    )
    return result


def reconstruct(saved, detail):
    """Identical results can be represented exactly by the original plus the new clock and capture."""
    if "new" in detail:
        return detail["new"]
    return {
        **saved,
        "capture": detail["capture"],
        "episode": {**saved["episode"], **{k: detail[k] for k in CLOCKS}},
        "notes": None,
    }


def compress(saved, new):
    d.check(new["notes"] is None, "no observer during re-execution")
    fields = {k: new["episode"][k] for k in CLOCKS}
    d.check(all(math.isfinite(x) and x >= 0 for x in fields.values()), "valid timing")
    detail = {"digest": logs.digest(new), "capture": new["capture"], **fields}
    if logs.digest(reconstruct(saved, detail)) != detail["digest"]:
        detail["new"] = new
    return detail


def first(a, b):
    """Zero-based position of the first difference including a shorter stream."""
    return next((i for i, (x, y) in enumerate(zip_longest(a, b)) if x != y), None)


def inspect(root, job, detail):
    saved = original(root, job)
    new = reconstruct(saved, detail)
    d.check(compress(saved, new) == detail, "complete repeat result digest")
    binding = {**{k: job[k] for k in ("task", "seed", "policy")}, "probe": False}
    pair = collect.reset(root / "frames" / job["task"], job["seed"])
    collect.inspect({"binding": binding, "result": new}, binding, pair)
    a, b = saved["episode"], new["episode"]
    changed = [
        k for k in sorted(saved) if k not in ("notes", "capture", "episode") and saved[k] != new[k]
    ]
    changed += [k for k in sorted(a) if k not in CLOCKS and a[k] != b[k]]
    return {
        **job,
        "match": "new" not in detail,
        "repeat_digest": detail["digest"],
        "differences": " ".join(changed) or ("serialization" if "new" in detail else ""),
        "repeat_outcome": b["outcome"],
        "same_success": saved["success"] == new["success"],
        "repeat_steps": len(b["actions"]),
        "first_action_difference": first(a["actions"], b["actions"]),
        "first_state_difference": first(a["state_hashes"], b["state_hashes"]),
        "rounded_channels": new["capture"]["rounded_channels"],
        "seconds": round(b["elapsed_s"], 6),
    }


def execute(root, job, source, dest, tag):
    """The sandbox sees the reset and fresh observations. Load prior actions only after execution."""
    d.check(sandbox.identifier(source) == job["policy"], "unaltered original source")
    d.check(not dest.exists(), "new repeat")
    env = MatchedStarts(collect._env, root / "frames" / job["task"], replay=True)
    repeated = sensors.evaluate(env, source, job["seed"])
    delta = compress(original(root, job), repeated)
    logs.write(dest, {"context": tag, "case": delta})


def run(root, work, jobs, identity, workers):
    journal = logs.read(results.DATA / "journal.json")
    sources = {}
    for job in jobs:
        version = job["version"]
        if version not in sources:
            _, sources[version] = export.rebuild(journal, job["task"], version=version)
        d.check(sandbox.identifier(sources[version]) == job["policy"], "verified source")
    work.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        binding = work / "inputs.json"
        if not binding.exists():
            d.check({p.name for p in work.iterdir()} == {".lock"}, "fresh work directory")
            logs.write(binding, identity)
        d.check(logs.read(binding) == identity, "same inputs on resume")
        tag = logs.digest(identity)
        completed = {}
        with records.ActiveTimer(work) as timer:
            for task in d.TASKS:
                subset = [j for j in jobs if j["task"] == task]
                with ProcessPoolExecutor(
                    max_workers=workers,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=(task,),
                ) as pool:
                    for i in range(0, len(subset), workers):
                        if (work / "PAUSE").exists():
                            raise collect.Paused("Closed-loop check paused between episodes")
                        pending = []
                        for job in subset[i : i + workers]:
                            dest = work / (job["record"] + ".json")
                            future = None
                            if not dest.exists():
                                future = pool.submit(
                                    execute, root, job, sources[job["version"]], dest, tag
                                )
                            pending.append((job, dest, future))
                        for job, dest, future in pending:
                            if future is not None:
                                future.result()
                            packet = logs.read(dest)
                            d.check(packet["context"] == tag, "same replay context")
                            detail = packet["case"]
                            if "new" in detail:
                                print(
                                    "Changed",
                                    job["record"],
                                    job["version"],
                                    job["index"],
                                    flush=True,
                                )
                            completed[job["record"]] = detail
                        n = min(len(subset), i + workers)
                        if i // workers % 4 == 0 or n == len(subset):
                            timer.checkpoint()
                            print(task, n, "/", len(subset), "executed", flush=True)
        return {"cases": completed, "timing": logs.read(work / "timing.json")}


def summary(rows):
    return {
        "records": len(rows),
        "matched": sum(r["match"] for r in rows),
        "same_success": sum(r["same_success"] for r in rows),
        "same_outcome": sum(r["repeat_outcome"] == r["outcome"] for r in rows),
        "commands": sum(r["steps"] for r in rows),
        "repeat_commands": sum(r["repeat_steps"] for r in rows),
        "rounded_resets": sum(r["rounded_channels"] > 0 for r in rows),
    }


def audit(root, jobs, raw):
    d.check(set(raw["cases"]) == {j["record"] for j in jobs}, "complete repeated panel")
    timing = raw["timing"]
    d.check(
        not timing["running"] and math.isfinite(timing["active_s"]) and timing["active_s"] > 0,
        "timer",
    )
    rows = [inspect(root, j, raw["cases"][j["record"]]) for j in jobs]
    primary = [r for r in rows if r["primary"]]
    report = {
        **context(jobs),
        "timing": timing,
        "all": summary(rows),
        "wins": summary([r for r in rows if r["outcome"] == "success"]),
        "primary": summary(primary),
        "by_arm": {
            task + "/" + arm: summary(
                [r for r in primary if r["task"] == task and r["primary"] == arm]
            )
            for task in d.TASKS
            for arm in d.ARMS
        },
    }
    return report, results.tabular(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Recount the stored repeats offline")
    mode.add_argument("--work", type=Path, help="Start or resume in a checkpoint directory")
    parser.add_argument("--publish", action="store_true", help="Publish the first completed run")
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    jobs = schedule()
    if args.publish:
        d.check(args.work and all(not p.exists() for p in (TABLE, OUT, RAW)), "fresh publication")
        register.publication(PLAN)
    for name, value in results.generate(args.root).items():
        d.check((results.DATA / name).read_bytes() == value, "reconstructed pilot evidence")
    if args.verify:
        release = logs.read(OUT)
        d.check(records.file_hash(RAW) == release.pop("sha256"), "closed-loop evidence hash")
        report, table = audit(args.root, jobs, json.loads(lzma.decompress(RAW.read_bytes())))
        d.check(report == release and table == TABLE.read_bytes(), "closed-loop comparison")
    else:
        raw = run(args.root, args.work, jobs, context(jobs), args.workers)
        report, table = audit(args.root, jobs, raw)
        if args.publish:
            packed = lzma.compress(json.dumps(raw, allow_nan=False, separators=(",", ":")).encode())
            with RAW.open("xb") as file:
                file.write(packed)
            with TABLE.open("xb") as file:
                file.write(table)
            logs.write(OUT, {**report, "sha256": hashlib.sha256(packed).hexdigest()})
    for key in ("all", "primary", "wins"):
        print(key, report[key])


if __name__ == "__main__":
    main()
