"""Publish the twelve controller choices without consulting any test record."""

import argparse
from pathlib import Path

from discovery import evolution, lab
from discovery.design import check
from search import logs

from . import journal, plan

NAMES = ("validation_wins", "validation_faults", "training_wins", "training_faults", "turn", "v")


def explain(rows, values, arm, choice):
    """Count ties before and after each component of the registered decision rule."""
    options = {}
    for program, version in evolution.variants(rows.values()):
        if program["arm"] in ("prefix", arm):
            name = version["name"]
            v = evolution.score(values[name])
            options[name] = (
                v["success"],
                -v["fault"],
                *evolution.rank(program, version),
            )
    ties = {}
    active = dict(options)
    for index, key in enumerate(NAMES):
        if active:
            best = max(rank[index] for rank in active.values())
            active = {n: rank for n, rank in active.items() if rank[index] == best}
        ties[key] = len(active)
    check(list(active) == ([] if choice is None else [choice]), "unique selection")
    version = None
    if choice is not None:
        family, variant = choice.split(".")
        version = rows[family]["versions"][int(variant)]
    return {
        "arm": arm,
        "eligible": len(options),
        "remaining": ties,
        "version": choice,
        "policy": version and version["policy"],
        "train": version and evolution.score(version["train"]),
        "validation": version and evolution.score(values[choice]),
    }


def document(root):
    receipt = journal.receipt(root, "validation")
    choices = []
    for repeat in journal.REPEATS:
        base = journal.folder(root, repeat)
        for task in plan.SPEC.tasks:
            data = journal.stage(base, "validation", task)["data"]
            rows = journal.proposals(base, task)
            values = data["validation"]
            check(data["selected"] == lab.choose(plan.SPEC, rows, values), "replicate election")
            for arm, choice in data["selected"].items():
                choices.append(
                    {"repeat": repeat, "task": task, **explain(rows, values, arm, choice)}
                )
    return {"validation": receipt, "choices": choices}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    path = journal.RECEIPTS / "choices.json"
    data = document(args.root)
    if args.freeze:
        check(not path.exists(), "selection already published")
        for i in journal.REPEATS:
            check(not (journal.folder(args.root, i) / "test").exists(), "no test opened")
        logs.write(path, data)
    check(logs.read(path) == data, "published selection")
    for item in data["choices"]:
        print(item["repeat"], item["task"], item["arm"], item["version"], item["validation"])


if __name__ == "__main__":
    main()
