"""Replay each recorded episode and repeat the original policy in fresh sandbox workers."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from discovery import closed_loop, physics
from discovery.design import STAGES, check
from experiments import records
from lessons import journal
from lessons import publish as files
from lessons import replay as engine
from search import logs
from study import register

from . import analysis, evidence, measure, plan, publish
from . import check as independent

OUT = plan.HERE / "replay"
SCOPE = plan.HERE / "REPLAY_RU.md"
MODES = engine.MODES


def schedule(trials):
    """Deduplicate on the episode binding, preserving the roles of all selected uses."""
    tasks = {}
    missing = 0
    for t in trials:
        if t["outcome"] == "interrupted":
            missing += 1
            continue
        item = {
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
        item["version"] = t["version"]
        record = item["record"]
        check(
            item["task"] in plan.SPEC.tasks
            and item["stage"] in STAGES
            and item["repeat"] in evidence.REPEATS
            and len(record) == 64
            and all(c in "0123456789abcdef" for c in record),
            "known trial",
        )
        job = tasks.setdefault(record, {**item, "primary": "", "paired": False})
        check(
            all(job[k] == v for k, v in item.items() if k != "version"), "same episode used twice"
        )
        if t["stage"] == "test":
            arm = t["arm"]
            check(arm in plan.SPEC.arms and arm not in job["primary"].split(), "single assignment")
            job["primary"] = (job["primary"] + " " + arm).strip()
        elif t["v1_difference"]:
            # Both versions are part of the measured pair, not just the later one.
            job["paired"] = True
    paired = {
        (j["repeat"], j["stage"], j["version"].split(".")[0], j["seed"])
        for j in tasks.values()
        if j["paired"]
    }
    for job in tasks.values():
        name, _, v = job["version"].partition(".")
        if v == "0" and (job["repeat"], job["stage"], name, job["seed"]) in paired:
            job["paired"] = True
    return list(tasks.values()), missing


def inputs(root, mode):
    independent.verify()
    plan.verify(history=False)
    check(
        mode in MODES
        and plan.SPEC.tasks == engine.plan.SPEC.tasks
        and evidence.REPEATS == journal.REPEATS,
        "matching runner dimensions",
    )
    trials = list(analysis.trials(root))
    csv = publish.OUT / "trials.csv"
    check(files.csv_bytes(trials) == csv.read_bytes(), "same raw ledger")
    jobs, missing = schedule(trials)
    metadata = {}
    for phase in STAGES:
        for task in plan.SPEC.tasks:
            part = [j for j in jobs if j["stage"] == phase and j["task"] == task]
            commands = sum(j["steps"] for j in part)
            metadata[f"{phase}/{task}"] = {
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
        "test": evidence.chain(root, "test"),
        "trials": records.file_hash(csv),
        "plan": records.file_hash(SCOPE),
        "evaluator": logs.code_hash(),
        "verification": {
            p.relative_to(plan.PROJECT).as_posix(): records.file_hash(p)
            for p in (
                Path(__file__).resolve(),
                Path(engine.__file__),
                Path(closed_loop.__file__),
                Path(physics.__file__),
                Path(measure.__file__),
            )
        },
        "missing_assignments": missing,
        "groups": metadata,
    }
    return jobs, identity, trials


def repeat_features(trials, details):
    """A missing or unchanged execution needs no second copy of the action stream."""
    for t in trials:
        if t["stage"] == "test":
            continue
        new = details.get(t["record"], {}).get("new")
        if new:
            metrics = measure.sample(*measure.project(new)) or {}
            yield {**t, **{k: metrics.get(k) for k in measure.METRICS}}
        else:
            yield t


def predictions(root, trials, details):
    """Replay the analysis of each claim, including missing events and failed comparisons."""
    grouped = {}
    for item in repeat_features(trials, details):
        key = (
            item["repeat"],
            item["task"],
            "validation" if item["stage"] == "validation" else "train",
        )
        grouped.setdefault(key, {}).setdefault(item["version"], []).append(item)
    rows = []
    for i in evidence.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            for name, r in journal.proposals(base, task).items():
                for panel in ("train", "validation"):
                    group = grouped.get((i, task, panel), {})
                    before = analysis.status(r["audit"]["expect"])
                    new = analysis.forecast(r, group)
                    item = new if isinstance(new, dict) else {}
                    vals = item.get("pairs_v0_v1", [])
                    rows.append(
                        {
                            "repeat": i,
                            "task": task,
                            "id": name,
                            "panel": panel,
                            "training_verdict": before,
                            "verdict": analysis.status(new),
                            "eligible": item.get("n", 0),
                            "delta": item.get("mean_v1_minus_v0"),
                            "values": json.dumps(vals, separators=(",", ":")),
                        }
                    )
    return rows


def effects(root, trials, blob):
    new = predictions(root, trials, engine.decode(blob)["cases"])
    old = independent.table(publish.OUT / "forecasts.csv")
    totals = {}
    for ref, now in zip(old, new, strict=True):
        check(
            all(ref[k] == str(now[k]) for k in ("repeat", "task", "id", "panel")),
            "repeated forecast",
        )
        group = totals.setdefault(now["panel"], Counter())
        group["all"] += 1
        group["same_verdict"] += ref["verdict"] == now["verdict"]
        group["same_reading_count"] += int(ref["eligible"]) == now["eligible"]
        group["same_mean"] += ref["delta"] == ("" if now["delta"] is None else str(now["delta"]))
    return {k: dict(v) for k, v in totals.items()}, files.csv_bytes(new)


def reconstruct(root, trials, jobs, identity, blob):
    item, table = engine.policy_report(root, jobs, identity, blob)
    inspection, forecast = effects(root, trials, blob)
    item.update(forecasts=inspection, forecasts_sha256=hashlib.sha256(forecast).hexdigest())
    return item, {"policy.csv": table, "forecasts.csv": forecast, "policy.json.xz": blob}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    cmd = parser.add_mutually_exclusive_group(required=True)
    cmd.add_argument("--work", type=Path)
    cmd.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    jobs, identity, trials = inputs(args.root, args.mode)
    print(
        "Selected", len(jobs), "recordings,", sum(j["steps"] for j in jobs), "actions", flush=True
    )
    path = args.output / (args.mode + ".json")
    if args.work:
        register.publication(SCOPE)
        register.publication(plan.RECEIPTS / "test.json")
        check(not path.exists(), "fresh replay results")
        args.output.mkdir(exist_ok=True, parents=True)
        finished = engine.run(args.root, args.work, jobs, identity, args.workers)
        engine.timer_ok(finished["timing"])
        if args.mode == "physics":
            logs.write(path, {**identity, "timing": finished["timing"]})
        else:
            report, payloads = reconstruct(
                args.root, trials, jobs, identity, engine.compress(finished)
            )
            for name, body in payloads.items():
                target = args.output / name
                if not target.exists():
                    with target.open("xb") as file:
                        file.write(body)
                check(target.read_bytes() == body, "same policy playback data")
            logs.write(path, report)
    report = logs.read(path)
    if args.mode == "physics":
        engine.timer_ok(report.pop("timing"))
        check(report == identity, "registered recorded motions")
    else:
        expected, payloads = reconstruct(
            args.root, trials, jobs, identity, (args.output / "policy.json.xz").read_bytes()
        )
        check(
            report == expected
            and all((args.output / k).read_bytes() == v for k, v in payloads.items()),
            "policy rerun coverage",
        )
        print(report["all"], report["forecasts"])
    print("Verified", args.mode)


if __name__ == "__main__":
    main()
