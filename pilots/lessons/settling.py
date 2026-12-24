"""Post-test stability diagnostic using the first pilot's unchanged free-dynamics check."""

import argparse
import time
from pathlib import Path

from discovery import collect
from discovery import settling as d2
from discovery.design import check
from experiments import records
from search import logs
from study import register

from . import check as independent
from . import films, journal, plan, publish, replay


def cases(trials):
    """One entry per distinct D2 win regardless of proposal, stage or assigned branch."""
    unique = {}
    for trial in trials:
        if trial["task"] != d2.KEY or trial["outcome"] != "success":
            continue
        key = trial["record"]
        item = {
            k: trial[k] for k in ("repeat", "stage", "record", "policy", "index", "seed", "version")
        }
        item["commands"] = trial["steps"]
        job = unique.setdefault(key, {**item, "assignments": []})
        check(
            key and all(job[k] == v for k, v in item.items() if k != "version"),
            "same successful episode",
        )
        check(trial["assignment"] not in job["assignments"], "distinct use")
        job["assignments"].append(trial["assignment"])
    return list(unique.values())


def derive(schedule, observations):
    table = d2.tabulate(schedule, observations)
    return {
        "test": logs.digest(logs.read(journal.RECEIPTS / "test.json")),
        "previous_method": records.file_hash(d2.PLAN),
        "code": records.file_hash(Path(d2.__file__)),
        "episodes": observations,
        "summary": d2.summary(table),
    }, publish.csv_bytes(table) if table else b""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=replay.OUT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Check the published numbers")
    mode.add_argument("--make", action="store_true", help="Record a fresh diagnostic")
    mode.add_argument("--repeat", action="store_true", help="Compare new measurements to published")
    args = parser.parse_args()
    independent.verify()
    schedule = cases(films.rows())
    json_file = args.output / "settling.json"
    csv_file = args.output / "settling.csv"
    if args.make:
        register.publication(journal.RECEIPTS / "test.json")
        check(not json_file.exists() and not csv_file.exists(), "new stability check")
    if not args.verify:
        start = time.monotonic()
        collect.initialize(d2.KEY)
        trials = []
        for job in schedule:
            result = d2.replay(journal.folder(args.root, job["repeat"]), job)
            print(job["stage"], job["index"], d2.pattern(result))
            trials.append(result)
        content, csv_data = derive(schedule, trials)
        elapsed = time.monotonic() - start
        if args.make:
            args.output.mkdir(exist_ok=True, parents=True)
            with csv_file.open("xb") as file:
                file.write(csv_data)
            logs.write(json_file, {**content, "elapsed_s": elapsed})
        print("Elapsed seconds", round(elapsed, 2))
    saved = logs.read(json_file)
    elapsed = saved.pop("elapsed_s")
    if args.verify:
        content, csv_data = derive(schedule, saved["episodes"])
    check(elapsed > 0 and saved == content and csv_file.read_bytes() == csv_data, "all D2 wins")
    print(content["summary"])


if __name__ == "__main__":
    main()
