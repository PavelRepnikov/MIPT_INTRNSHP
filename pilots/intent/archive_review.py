"""Recount the earlier four-task comparison from tables, optionally using raw sensor logs."""

import argparse
import hashlib
from pathlib import Path

from discovery import design as first
from discovery import progress as milestones
from discovery.design import check
from experiments import records
from lessons import journal, publish
from lessons import plan as second
from search import logs
from study import register

from . import archive_choices as sample
from . import check as independent
from . import markers, progress

OUT = sample.OUT / "results"
CSV = {s.HERE.name: s.HERE / "results/trials.csv" for s in (first, second)}
FIELDS = ("close", "rise", "hold")


def panels(study):
    """Only original training and validation assignments. No held-out trials."""
    rows = [
        {"repeat": "1", **r}
        for r in independent.table(CSV[study])
        if r["stage"] in ("prefix", "fork", "validation")
    ]
    n = {"discovery": 3168, "lessons": 2772}[study]
    check(len(rows) == len({r["record"] for r in rows}) == n, "all distinct earlier recordings")
    return rows


def raw_rows(roots, trials):
    for study, group in trials.items():
        for r in group:
            path = roots[study]
            if study == "lessons":
                path = journal.folder(path, int(r["repeat"]))
            file = journal.episode_path(path, r["stage"], r["task"], r["policy"], int(r["seed"]))
            packet = logs.read(file)
            check(logs.digest(packet) == r["record"], "same earlier recording")
            values, outcome = markers.observe(packet["result"])
            check(outcome == r["outcome"], "reconstructed earlier trial")
            yield {"record": r["record"], **values}


def stored_rows():
    for row in independent.table(OUT / "readings.csv"):
        yield {**row, **{k: int(row[k]) if row[k] else None for k in FIELDS}}


def observed(study, group, training, readings):
    for r in group:
        record = r["record"]
        item = readings[record]
        i = int(r["index"])
        key = f"{study}/{r['repeat']}/{r['version']}"
        if r["stage"] != "validation":
            check(item == training[key][i], "same readings as at choice time")
        n = int(r["steps"])
        status = "missing" if r["outcome"] == "interrupted" else "seen" if n else "empty"
        c, up, hold = (item[k] for k in FIELDS)
        check(
            item["status"] == status
            and (c is None or 0 <= c < n)
            and (up is None or c is not None and c + 3 <= up <= n)
            and (hold is None or up is not None and up <= hold <= n),
            "earlier sensor timeline",
        )
        target = milestones.OBJECT[r["task"]] + "lifted"
        yield {
            **item,
            "task": r["task"],
            "panel": progress.panel(r["stage"]),
            "lifted": target in {s.split("=")[0] for s in r["milestones"].split()},
        }


def verify_options(study, item, groups, training):
    repeat, task = item["repeat"], item["task"]
    options = []
    for (i, key, panel, name), rows in groups.items():
        if (i, key, panel) != (repeat, task, "train") or name.split("-")[1] not in (
            "prefix",
            item["arm"],
        ):
            continue
        observations = training[f"{study}/{i}/{name}"]
        labels = [rows[k]["outcome"] for k in range(len(rows))]
        options.append(markers.summarize(name, observations, labels))
    order = lambda row: row["version"]
    check(
        sorted(options, key=order) == sorted(item["options"], key=order)
        and markers.compare(options) == item["selected"],
        "complete training-only choice",
    )


def outputs(roots=None):
    decision = logs.read(sample.SAMPLE)
    check(
        decision["rule"] == records.file_hash(Path(markers.__file__))
        and decision["scope"] == records.file_hash(sample.SCOPE)
        and decision["code"] == records.file_hash(Path(sample.__file__)),
        "same earlier rule",
    )
    if roots:
        check(
            sample.prepare(roots["discovery"], roots["lessons"]) == decision,
            "prior choices from raw archives",
        )
    trials = {key: panels(key) for key in CSV}
    data = list(raw_rows(roots, trials) if roots else stored_rows())
    readings = {r["record"]: r for r in data}
    check(
        len(data) == len(readings)
        and set(readings) == {t["record"] for group in trials.values() for t in group},
        "exact archive coverage",
    )
    choices, accuracy = [], []
    for study, group in trials.items():
        evidence = list(observed(study, group, decision["readings"], readings))
        tasks = first.TASKS if study == "discovery" else second.SPEC.tasks
        groups = progress.group(group)
        selected = [c for c in decision["choices"] if c["study"] == study]
        for c in selected:
            verify_options(study, c, groups, decision["readings"])
        choices.extend({"study": study, **r} for r in progress.compare(groups, selected))
        accuracy.extend(
            {"study": study, **r}
            for r in progress.confusion(evidence, tasks=tasks, panels=("train", "validation"))
        )
    check(len(choices) == 60 and len(accuracy) == 36, "twenty decisions and two earlier panels")
    result = {
        name + ".csv": publish.csv_bytes(items)
        for name, items in (("readings", data), ("choices", choices), ("accuracy", accuracy))
    }
    summary = {
        "training": logs.digest(decision),
        "sources": {k: records.file_hash(path) for k, path in CSV.items()},
        "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in result.items()},
        "choices": {
            rule: {
                k: sum(r[k] for r in choices if r["rule"] == rule)
                for k in (
                    "changed",
                    "n",
                    "lifts",
                    "wins",
                    "lifted_gains",
                    "lifted_losses",
                    "success_gains",
                    "success_losses",
                    "proposal_faults",
                )
            }
            for rule in markers.RULES
        },
    }
    return {**result, "summary.json": publish.json_bytes(summary)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery", type=Path)
    parser.add_argument("--lessons", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    roots = {"discovery": args.discovery, "lessons": args.lessons}
    if bool(args.discovery) != bool(args.lessons) or args.write and not all(roots.values()):
        parser.error("Pass both archive roots together. Writing requires both.")
    if args.write:
        register.publication(sample.SAMPLE)
    files = outputs(roots if args.discovery else None)
    if args.write:
        publish.write(files, OUT)
    publish.verify(files, OUT)
    print(logs.read(OUT / "summary.json")["choices"])


if __name__ == "__main__":
    main()
