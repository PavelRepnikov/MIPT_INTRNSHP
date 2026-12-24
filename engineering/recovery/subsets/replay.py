"""Use four new workers to repeat every distinct phase experiment execution."""

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from search import logs

from .. import metrics, replay
from .. import protocol as p
from ..protocol import require
from . import design as d
from . import run
from .observations import Study

OUTPUT = d.HERE / "replication"
CACHE = d.ROOT.with_name(d.ID + "-repeat")


def outcomes(values):
    return Counter(
        positions=len(values),
        insertions=values.count("success"),
        faults=sum(x in metrics.ERRORS for x in values),
        missing=sum(x in metrics.MISSING for x in values),
    )


def estimates(study, repeated):
    """What would have changed? Retain the original assignments in the repeat comparison."""
    agreement, totals = Counter(), defaultdict(Counter)
    for slot, pair in study.pairs.items():
        for arm in p.ARMS:
            proposal = pair["arms"][arm]
            data = study.values(slot, arm, repeated)
            if any("interrupted" in row for row in data.values()):
                agreement["unverified"] += 1
                continue
            new = d.decide(data, proposal["full"], pair["site"])
            agreement["same" if new["selected"] == proposal["selected"] else "changed"] += 1
        for label in study.assignments[slot]["entries"]:
            name = study.deployment(slot, label)
            totals[label].update(outcomes(repeated["test"][slot, name]))
    return {
        "screen_assignment_check": dict(agreement),
        "fresh_with_original_choices": {k: dict(v) for k, v in totals.items()},
    }


SCHEDULE = replay.Schedule(
    ("test", "screen"),
    ("recovery/subsets/observations.py", "recovery/subsets/replay.py"),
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
