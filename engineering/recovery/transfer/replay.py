"""Repeat all distinct transfer cases in a separate cache with four new workers."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from search import logs

from .. import replay
from ..protocol import require
from . import design as d
from . import run
from .observations import Study

OUTPUT = d.HERE / "replication"
CACHE = d.ROOT.with_name(d.ID + "-repeat")


def estimates(study, repeated):
    """Check selections without changing them. Score the original assignments again."""
    decisions, totals = Counter(), {}
    for slot, pair in study.pairs.items():
        screen = {name: outcomes for (s, name), outcomes in repeated["screen"].items() if s == slot}
        if any("interrupted" in v for v in screen.values()) or not d.complete(screen["policy000"]):
            decisions["unverified"] += len(d.ARMS)
        elif screen["policy000"] != list(study.series("screen", slot, "policy000").outcomes):
            decisions["recipient_changed"] += len(d.ARMS)
        else:
            current = d.select(pair["rows"], screen)
            for arm, rank in pair["selected"].items():
                decisions["same" if current[arm] == rank else "changed"] += 1
        table = totals[pair["study"]] = {}
        for label in study.assignments[slot]["entries"]:
            name = study.deployment(slot, label)
            row = repeated["test"][slot, name]
            table[label] = {
                "insertions": row.count("success"),
                "faults": d.faults(row),
                "missing": row.count("interrupted"),
            }
    return {"screen_assignment_check": dict(decisions), "fresh_with_original_choices": totals}


SCHEDULE = replay.Schedule(
    ("test", "screen"),
    ("recovery/transfer/observations.py", "recovery/transfer/replay.py"),
    estimates,
)


def verify(study, output=OUTPUT):
    require(logs.read(output / "manifest.json")["workers"] == 4, "four replay workers")
    return replay.verify(study, output, schedule=SCHEDULE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "save", "verify"))
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    run.run("test", audit=True)
    study = Study()
    if args.action == "collect":
        replay.rerun(study, args.cache, 4, SCHEDULE.stages, schedule=SCHEDULE)
        return
    if args.action == "save":
        result = replay.save(study, args.cache, args.output, schedule=SCHEDULE)
    else:
        result = verify(study, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
