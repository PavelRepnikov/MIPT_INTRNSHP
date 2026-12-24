"""Apply the frozen post-search tie rules to the original two training archives."""

import argparse
from pathlib import Path

from discovery import design as first
from discovery import evolution, registry
from discovery.design import check
from experiments import records
from lessons import journal
from lessons import plan as second
from search import logs
from study import register

from . import markers, plan

SCOPE = plan.HERE / "ARCHIVES_RU.md"
OUT = plan.HERE / "archives"
SAMPLE = OUT / "training.json"


def contexts(first_root, second_root):
    prior = {s: logs.read(first.RECEIPTS[s]) for s in ("prefix", "fork")}
    layouts = logs.read(first.LOCK)["plan"]["layouts"]
    for task in first.TASKS:
        rows = {}
        for stage in ("prefix", "fork"):
            rows.update(registry.load(first_root, stage, task, prior)["rows"])
        yield ("discovery", 1, task, first.ARMS, first_root, layouts[task]["train"], rows)
    journal.receipt(second_root, "fork")
    panels = logs.read(second.LOCK)["design"]["search"]["panels"]
    for i in journal.REPEATS:
        base = journal.folder(second_root, i)
        for task in second.SPEC.tasks:
            yield (
                "lessons",
                i,
                task,
                second.SPEC.arms,
                base,
                panels[task]["train"],
                journal.proposals(base, task),
            )


def evaluate(base, seeds, variant, parent):
    """Match the original outcomes, then project only commands and proprioception."""
    outcomes = []
    observed = []
    stage = "prefix" if parent["arm"] == "prefix" else "fork"
    policy = variant["policy"]
    for seed, row in zip(seeds, variant["train"], strict=True):
        path = journal.episode_path(base, stage, parent["task"], policy, seed)
        packet = logs.read(path)
        key = packet["binding"]
        check(
            (key["policy"], key["seed"]) == (policy, seed), "original training controller and seed"
        )
        info, outcome = markers.observe(packet["result"])
        check(outcome == row["result"], "original training score")
        observed.append({"record": logs.digest(packet), **info})
        outcomes.append(outcome)
    return markers.summarize(variant["name"], observed, outcomes), observed


def prepare(first_root, second_root):
    choices = []
    traces = {}
    seen = 0
    for study, i, task, arms, base, seeds, rows in contexts(first_root, second_root):
        info = {}
        for parent, variant in evolution.variants(rows.values()):
            check(parent["task"] == task and parent["arm"] in ("prefix", *arms), "local history")
            result, signals = evaluate(base, seeds, variant, parent)
            name = variant["name"]
            info[name] = result
            traces[f"{study}/{i}/{name}"] = signals
            seen += len(signals)
        for arm in arms:
            local = [r for r in rows.values() if r["arm"] in ("prefix", arm)]
            options = [info[v["name"]] for _, v in evolution.variants(local)]
            selected = markers.compare(options)
            leader = evolution.leader(local)
            check(leader and selected["native"] == leader[1]["name"], "legacy training leader")
            choices.append(
                {
                    "study": study,
                    "repeat": i,
                    "task": task,
                    "arm": arm,
                    "options": options,
                    "selected": selected,
                }
            )
    check(
        len(choices) == 20 and len(traces) == 270 and seen == 1620,
        "two complete earlier training archives",
    )
    return {
        "scope": records.file_hash(SCOPE),
        "rule": records.file_hash(Path(markers.__file__)),
        "code": records.file_hash(Path(__file__)),
        "previous": [
            logs.digest(logs.read(p))
            for p in (first.RECEIPTS["fork"], journal.RECEIPTS / "fork.json")
        ],
        "choices": choices,
        "readings": traces,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery", type=Path, default=first.ROOT)
    parser.add_argument("--lessons", type=Path, default=second.ROOT)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        for path in (
            SCOPE,
            Path(__file__).resolve(),
            markers.saved(),
            Path(markers.__file__).resolve(),
        ):
            register.publication(path)
        check(not OUT.exists() and not OUT.is_symlink(), "new archive analysis")
    data = prepare(args.discovery, args.lessons)
    if args.freeze:
        OUT.mkdir()
        logs.write(SAMPLE, data)
    check(data == logs.read(SAMPLE), "verified historical choices")
    print(
        "Selected",
        len(data["choices"]),
        "sets using",
        len(data["readings"]),
        "versions",
        logs.digest(data),
    )


if __name__ == "__main__":
    main()
