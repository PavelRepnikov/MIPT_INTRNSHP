"""Audit consecutive repairs from search proposals alone, without validation or test scores."""

import argparse
from collections import Counter
from itertools import groupby
from pathlib import Path

from search import logs
from study import design, register

from . import diagnostics
from .check_main import require, rows

RETRY = {"invalid", "duplicate", "failed"}
RESULTS = Path(__file__).resolve().parent / "results"


def trace(proposals):
    """Trace one complete search. A retry refers to the previous slot, even for anchored edits."""
    ancestry = []
    winning = set()
    evaluated = set()
    attempts = []
    depth = 0
    for i, p in enumerate(proposals, 1):
        parent = int(p["parent"] or 0)
        require(int(p["slot"]) == i and 0 <= parent < i, "repair ancestry")
        require(p["status"] in RETRY | {"evaluated", "interrupted"}, "proposal status")
        editing = p["method"] != "fresh" and i > design.FOUNDERS
        retry = editing and proposals[i - 2]["status"] in RETRY
        expected = "mutate" if editing and evaluated else "initialize"
        if retry:
            expected = "repair"
        require(p["operation"] == expected, "repair schedule")
        if expected == "initialize":
            require(parent == 0, "founder parent")
        elif expected == "mutate":
            require(parent in evaluated, "mutation parent")
        else:
            require(parent == i - 1, "repair parent")
        ancestry.append({i} | (ancestry[parent - 1] if parent else set()))
        depth = depth + 1 if retry else 0
        if retry:
            first = proposals[i - depth - 1]
            attempts.append(
                {
                    "job": p["job"],
                    "slot": i,
                    "trigger_slot": i - depth,
                    "trigger_status": first["status"],
                    "prior_status": proposals[i - 2]["status"],
                    "attempt": depth,
                    "alternative_available": int(bool(evaluated)),
                    "origin": p["origin"],
                    "output_tokens": int(p["output_tokens"]),
                    "status": p["status"],
                    "search_wins": int(p["successes"]),
                }
            )
        if p["status"] == "evaluated":
            evaluated.add(i)
            if int(p["successes"]):
                winning.update(ancestry[-1])
    # A proposal on a winning path may be an invalid intermediate retry.
    # This is proposal ancestry, not an assertion that the code was inherited.
    return [{**a, "on_winning_path": int(a["slot"] in winning)} for a in attempts]


def summarize(attempts):
    for depth, group in groupby(
        sorted(attempts, key=lambda a: a["attempt"]), lambda a: a["attempt"]
    ):
        batch = list(group)
        counts = Counter(a["status"] for a in batch)
        live = [a for a in batch if a["origin"] == "live"]
        yield {
            "attempt": depth,
            "slots": len(batch),
            "jobs": len({a["job"] for a in batch}),
            "groups": len({a["job"].rsplit("/", 1)[0] for a in batch}),
            "live": len(live),
            "live_output_tokens": sum(a["output_tokens"] for a in live),
            "alternative_available": sum(a["alternative_available"] for a in batch),
            **{
                s: counts[s] for s in ("evaluated", "invalid", "duplicate", "failed", "interrupted")
            },
            "search_wins": sum(a["search_wins"] for a in batch),
            "on_winning_path": sum(a["on_winning_path"] for a in batch),
        }


def extract(path):
    plan = logs.read(register.LOCK)["plan"]
    jobs = list(design.jobs(plan))
    proposals = rows(path / "proposals.csv")
    require(
        [(p["job"], int(p["slot"]), p["method"]) for p in proposals]
        == [(j.key, i, j.condition) for j in jobs for i in range(1, plan["slots"] + 1)],
        "registered job schedule",
    )
    attempts = []
    for _, group in groupby(proposals, key=lambda p: p["job"]):
        attempts.extend(trace(list(group)))
    return {"attempts": attempts, "summary": list(summarize(attempts))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registered", type=Path, default=RESULTS / "registered")
    parser.add_argument("--output", type=Path, default=RESULTS / "repairs")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    tables = extract(args.registered)
    if not args.verify:
        args.output.mkdir(parents=True)
    for name, items in tables.items():
        path = args.output / f"{name}.csv"
        if args.verify:
            require(rows(path) == [{k: str(v) for k, v in a.items()} for a in items], name)
        else:
            diagnostics._csv(path, items)
    print(f"Traced {len(tables['attempts'])} repair slots.")


if __name__ == "__main__":
    main()
