"""Repeat confirmation episodes once in a separate cache using four workers."""

import argparse
import json
import os
from pathlib import Path

from search import logs

from .. import replay
from ..protocol import require
from . import check, run
from . import design as d
from .observations import Study

OUTPUT = d.HERE / "replication"
CACHE = d.ROOT.with_name(d.ID + "-repeat")


def estimates(study, repeated):
    original = repeated["test"][d.SLOT, "parent"]
    counts = {}
    for slot, label in study.order("test"):
        values = repeated["test"][slot, label]
        pairs = [(x, y) for x, y in zip(original, values, strict=True) if check.GAP not in (x, y)]
        counts[label] = {
            "paired": len(pairs),
            "wins": sum(y == check.WIN for x, y in pairs),
            "faults": sum(y in check.FAULTS for x, y in pairs),
            "lost": sum(x == check.WIN and y != check.WIN for x, y in pairs),
            "converted": sum(x in check.FAULTS and y == check.WIN for x, y in pairs),
        }
    return {"paired_outcomes": counts}


SCHEDULE = replay.Schedule(
    d.STAGES,
    ("recovery/confirmation/observations.py", "recovery/confirmation/replay.py"),
    estimates,
)


def verify(study, output=OUTPUT):
    require(logs.read(output / "manifest.json")["workers"] == 4, "confirmation repeat workers")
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
    run.run(audit=True)
    study = Study()
    if args.action == "collect":
        replay.rerun(study, args.cache, 4, d.STAGES, schedule=SCHEDULE)
        return
    if args.action == "save":
        result = replay.save(study, args.cache, args.output, schedule=SCHEDULE)
    else:
        result = verify(study, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
