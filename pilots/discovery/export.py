"""Recreate a model-written policy for the isolated evaluator, without an API call."""

import argparse
from pathlib import Path

from evaluator import sandbox
from search import logs

from . import check, program, results
from . import design as d


def rebuild(journal, key, arm=None, version=None):
    if (arm is None) == (version is None):
        raise ValueError("Choose one selection or one recorded version")
    if arm is not None:
        version = journal["decisions"]["validation"][key]["selected"][arm]
    if not version:
        raise ValueError("No program was available for that pool")
    for row in results.all_rows(journal, key).values():
        for v in row["versions"]:
            if v["name"] != version:
                continue
            generation = journal["calls"][row["name"]]["response"]["generation"]
            d.check(row["text"] == check.clean(generation["source"]), "original model text")
            d.check(program.inspect(row["text"]) == row["code"], "recorded Python structure")
            source = program.bind(row["text"], v["v"])
            d.check(sandbox.identifier(source) == v["policy"], "exact bytes sent to the worker")
            return version, source
    raise ValueError("Unknown task version or rejected program")


def save(path, source):
    if path.suffix != ".py":
        raise ValueError("Specify a new .py file for use with the evaluator")
    with path.open("xb") as file:
        file.write(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=d.TASKS)
    parser.add_argument("--out", type=Path, required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--choice", choices=d.CHOICES)
    target.add_argument("--version")
    args = parser.parse_args()
    check.verify()
    version, raw = rebuild(
        logs.read(results.DATA / "journal.json"), args.task, args.choice, args.version
    )
    save(args.out, raw)
    print(d.TASKS[args.task], version, sandbox.identifier(raw), args.out)
    print("Untrusted program. Run it only through the isolated evaluator.")


if __name__ == "__main__":
    main()
