"""Recheck every successful D2 assembly without support from the robot."""

import argparse
import time
from pathlib import Path

from discovery import collect
from discovery import settling as d2
from discovery.design import check
from experiments import records
from lessons import journal
from lessons import publish as files
from lessons.settling import cases
from search import logs
from study import register

from . import check as independent
from . import plan, publish, replay


def schedule():
    independent.verify()
    return cases(
        [
            {**r, **{k: int(r[k]) for k in ("repeat", "index", "seed", "steps")}}
            for r in independent.table(publish.OUT / "trials.csv")
        ]
    )


def derive(jobs, observations):
    table = d2.tabulate(jobs, observations)
    return {
        "test": logs.digest(logs.read(plan.RECEIPTS / "test.json")),
        "previous_method": records.file_hash(d2.PLAN),
        "code": records.file_hash(Path(d2.__file__)),
        "episodes": observations,
        "summary": d2.summary(table),
    }, files.csv_bytes(table) if table else b""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=replay.OUT)
    action = parser.add_mutually_exclusive_group(required=True)
    for name in ("make", "repeat", "verify"):
        action.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    jobs = schedule()
    dest = args.output / "settling.json"
    csv = args.output / "settling.csv"
    if args.make:
        register.publication(plan.RECEIPTS / "test.json")
        check(not dest.exists() and not csv.exists(), "new diagnostic")
    if not args.verify:
        start = time.monotonic()
        observations = []
        if jobs:
            collect.initialize(d2.KEY)
        for job in jobs:
            result = d2.replay(journal.folder(args.root, job["repeat"]), job)
            print(job["repeat"], job["stage"], job["index"], d2.pattern(result), flush=True)
            observations.append(result)
        item, data = derive(jobs, observations)
        if args.make:
            args.output.mkdir(exist_ok=True, parents=True)
            with csv.open("xb") as file:
                file.write(data)
            logs.write(dest, {**item, "elapsed_s": time.monotonic() - start})
    saved = logs.read(dest)
    elapsed = saved.pop("elapsed_s")
    if args.verify:
        item, data = derive(jobs, saved["episodes"])
    check(elapsed > 0 and item == saved and csv.read_bytes() == data, "unsupported motion")
    print(saved["summary"])


if __name__ == "__main__":
    main()
