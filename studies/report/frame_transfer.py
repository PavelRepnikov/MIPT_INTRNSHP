"""Evaluate the frozen frame warnings on the original test table, without scoring again."""

import argparse
from collections import defaultdict
from pathlib import Path

from search import evaluation, logs
from study import design, register

from . import check_main, diagnostics, frame_check


def site(record):
    name, line = record["exception"], record["line"]
    return (name, int(line)) if name and line else None


def compare(task, frames, trials):
    seeds = frame_check.PROBES[task][2]
    if set(frames) != set(seeds):
        raise ValueError("Incomplete frame check")
    errors = [t for t in trials if t["outcome"] in evaluation.ERRORS]
    first = [t for t in errors if not int(t["steps"])]
    win = sum(t["outcome"] == "success" for t in trials)
    for rule, second in [("first_two", seeds[1]), *[("missing_target", s) for s in seeds[2:]]]:
        warnings = [frames[s] for s in (seeds[0], second) if frames[s]["outcome"] != "valid"]
        sites = {site(w) for w in warnings} - {None}
        matched = sum(site(t) in sites for t in first)
        yield {
            "rule": rule,
            "warn": bool(warnings),
            "assigned": len(trials),
            "missing": sum(t["outcome"] == "interrupted" for t in trials),
            "first": len(first),
            "later": len(errors) - len(first),
            "same_site": matched,
            "wins": win,
        }


def summarize(rows, distinct):
    rows = [r for r in rows if r["first_use"] or not distinct]
    warnings = [r for r in rows if r["warn"]]
    return {
        "unit": "source" if distinct else "job",
        "n": len(rows),
        "warn": len(warnings),
        "first_error": sum(bool(r["first"]) for r in rows),
        "warn_with_first_error": sum(bool(r["first"]) for r in warnings),
        "warn_without_first_error": sum(not r["first"] for r in warnings),
        "same_site": sum(bool(r["same_site"]) for r in warnings),
        "warn_with_wins": sum(bool(r["wins"]) for r in warnings),
        **{
            f"{k}_episodes": sum(r[k] for r in rows)
            for k in ("assigned", "first", "later", "missing", "wins")
        },
        **{
            f"warn_{k}_episodes": sum(r[k] for r in warnings)
            for k in ("first", "same_site", "later", "wins")
        },
    }


def join(commands, panels, faults, selection, plan):
    frames, cases = defaultdict(dict), defaultdict(dict)
    for r in commands:
        task = r["job"].split("/")[0]
        suite = frames[task, r["policy"]]
        if r["frame"] in suite:
            raise ValueError("Repeated probe")
        suite[r["frame"]] = r
    test_faults = [r for r in faults if r["stage"] == "test"]
    pending = {(r["job"], r["scene"]): r for r in test_faults}
    if len(pending) != len(test_faults):
        raise ValueError("Repeated fault record")
    for row in panels:
        if row["panel"] != "test":
            continue
        key, scene = row["job"], row["scene"]
        if scene in cases[key] or row["policy"] != selection[key]["policy"]:
            raise ValueError("Repeated scene or wrong selection")
        t = row
        if row["outcome"] in (*evaluation.ERRORS, "interrupted", "empty"):
            t = pending.pop((key, scene), None)
            if t is None:
                raise ValueError("Missing fault record")
            if t["outcome"] != row["outcome"] or t["steps"] != row["steps"]:
                raise ValueError("Mismatched fault")
        cases[key][scene] = t
    if pending or set(cases) != set(selection):
        raise ValueError("Missing or extra test assignments")
    seen = set()
    for job in design.jobs(plan):
        key = job.key
        ref = job.task, selection[key]["policy"]
        if set(cases[key]) != {str(s) for s in plan["panels"][job.task]["test"]}:
            raise ValueError("Different test layouts")
        for r in compare(job.task, frames[ref], list(cases[key].values())):
            yield {
                "task": job.task,
                "job": key,
                "policy": ref[1],
                "first_use": ref not in seen,
                **r,
            }
        seen.add(ref)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--registered", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, required=True)
    args = parser.parse_args()
    saved = logs.read(Path(__file__).parent / "results" / "frames" / "commands.json")
    selection = logs.read(register.SELECTION)
    if saved["search"] != selection["search"]:
        raise ValueError("Different search")
    rows = list(
        join(
            saved["commands"],
            check_main.rows(args.registered / "panels.csv"),
            check_main.rows(args.diagnostics / "panel_faults.csv"),
            selection["programs"],
            design.main_plan(),
        )
    )
    total = []
    for task, rule in sorted({(r["task"], r["rule"]) for r in rows}):
        part = [r for r in rows if r["task"] == task and r["rule"] == rule]
        for distinct in (False, True):
            total.append({"task": task, "rule": rule, **summarize(part, distinct)})
    args.directory.mkdir(parents=True, exist_ok=False)
    diagnostics._csv(args.directory / "jobs.csv", rows)
    diagnostics._csv(args.directory / "summary.csv", total)


if __name__ == "__main__":
    main()
