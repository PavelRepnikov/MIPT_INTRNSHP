"""Read the request budget and stage journals without opening an evaluation result."""

import argparse
import json
from pathlib import Path

from search import logs

from . import design as d
from . import lab, repeats


def budget(folder, schedule):
    """Count durable reservations, even if a process stopped before a reply arrived."""
    names = {path.parent.name for path in folder.glob("*/request.json")}
    d.check(names <= set(schedule), "known request slots")
    totals = {
        "limit": len(schedule),
        "reserved": len(names),
        "remaining": len(schedule) - len(names),
        "replies": 0,
        "missing": 0,
        "unresolved": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "latest": None,
    }
    for name in schedule:
        if name not in names:
            continue
        totals["latest"] = name
        reply = folder / name / "response.json"
        if not reply.is_file():
            totals["unresolved"] += 1
            continue
        packet = logs.read(reply)
        req = logs.read(reply.with_name("request.json"))
        d.check(req["slot"] == name and packet["request"] == logs.digest(req), "response binding")
        if packet["generation"] is None:
            totals["missing"] += 1
            continue
        totals["replies"] += 1
        for key in ("input_tokens", "output_tokens"):
            n = packet["generation"][key]
            d.check(type(n) is int and n >= 0, "usage")
            totals[key] += n
    return totals


def repeated(root, manifest, config):
    """Total reservations across independent histories, including partial ones."""
    d.check(repeats.plan(lab.describe(config), manifest["repeats"]) == manifest, "study allocation")
    costs = budget(root / "requests", [])
    stages = []
    paused = (root / "PAUSE").exists()
    for i in range(1, manifest["repeats"] + 1):
        prefix = repeats.label(i)
        path = root / prefix
        spec = repeats.part(manifest, i)
        if (path / "manifest.json").is_file():
            d.check(logs.read(path / "manifest.json") == spec, "repeat identity")
        else:
            d.check(not (path / "requests").exists(), "no unregistered calls")
        report = single(path, config.tasks, spec["slots"], True)
        paused |= report["pause_requested"]
        row = report["budget"]
        for field in costs:
            if field != "latest":
                costs[field] += row[field]
        if row["latest"]:
            costs["latest"] = prefix + "/" + row["latest"]
        stages.extend({**r, "task": prefix + "/" + r["task"]} for r in report["stages"])
    d.check(costs["limit"] == manifest["request_cap"], "total repeat budget")
    return {"budget": costs, "pause_requested": paused, "stages": stages}


def inspect(root):
    d.check(root.is_dir(), "existing journal")
    lab_run = (root / "manifest.json").exists()
    if lab_run:
        manifest = logs.read(root / "manifest.json")
        fields = manifest["spec"]
        config = lab.Experiment(**{**fields, "tasks": tuple(fields["tasks"])})
        if "repeats" in manifest:
            return repeated(root, manifest, config)
        tasks = config.tasks
        slots = [slot.name for _, slot in lab.schedule(config)]
        d.check(
            slots == manifest["slots"] and len(slots) == manifest["request_cap"], "lab allocation"
        )
    else:
        tasks = tuple(d.TASKS)
        slots = [slot.name for slot in d.schedule()]
    return single(root, tasks, slots, lab_run)


def single(root, tasks, slots, lab_run):
    costs = budget(root / "requests", slots)
    stages = []
    for stage in d.STAGES:
        for task in tasks:
            path = root / stage / task
            seal = path / "seal.json"
            if seal.is_file():
                receipt = logs.read(seal)
                summary = receipt["summary"] if lab_run else receipt
                n, state = summary["distinct"], "sealed"
            elif path.exists():
                n = sum(1 for _ in (path / "episodes").glob("*/*.json"))
                state = "open"
            else:
                n, state = 0, "pending"
            stages.append({"stage": stage, "task": task, "state": state, "reservations": n})
    return {"budget": costs, "pause_requested": (root / "PAUSE").exists(), "stages": stages}


def format_report(report):
    c = report["budget"]
    lines = [
        f"Requests reserved {c['reserved']}/{c['limit']}. Remaining {c['remaining']}.",
        f"Replies {c['replies']}, missing {c['missing']}, unresolved {c['unresolved']}.",
        f"Reported tokens {c['input_tokens']:,} input and {c['output_tokens']:,} output.",
    ]
    if c["latest"]:
        lines.append("Last reserved slot " + c["latest"])
    if report["pause_requested"]:
        lines.append("Pause requested. In-flight work may still be completing.")
    lines.append("Simulator reservations include unfinished trials.")
    for stage in d.STAGES:
        group = [r for r in report["stages"] if r["stage"] == stage]
        items = [f"{r['task']} {r['reservations']} ({r['state']})" for r in group]
        lines.append(f"{stage:<11} " + "   ".join(items))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--root", type=Path, default=d.ROOT, help="Local or restored pilot data")
    source.add_argument("--series", help="Name used by discovery.lab run")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = inspect(lab.directory(args.series) if args.series is not None else args.root)
    print(json.dumps(report, indent=2) if args.json else format_report(report))


if __name__ == "__main__":
    main()
