"""After testing, compare public movement markers with private event labels and validation outcomes."""

import argparse
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

from discovery import progress, sensors
from discovery.design import check
from lessons import journal
from lessons import publish as files
from search import logs

from . import analysis, evidence, markers, origin, plan, publish
from . import check as independent

OUT = plan.HERE / "diagnostics"
COMMANDS = {"arm_steps", "turn_steps", "close_runs", "close_step"}
SIGNALS = ("close", "rise", "hold")


def panel(stage):
    return "train" if stage in analysis.TRAIN else stage


def rows_for(root, trials, training):
    """Report one row for each distinct recorded execution, even when it yielded no action."""
    unique = {}
    for trial in trials:
        t = {**trial, **{k: int(trial[k]) for k in ("repeat", "seed", "index", "steps")}}
        ref = t["record"]
        if not ref:
            check(not t["policy"] and t["outcome"] == "interrupted", "no selected policy")
            continue
        check((t["first_use"] == "True") == (ref not in unique), "one charge per recording")
        if ref not in unique:
            base = journal.folder(root, t["repeat"])
            path = journal.episode_path(base, t["stage"], t["task"], t["policy"], t["seed"])
            packet = logs.read(path)
            check(logs.digest(packet) == ref, "sensor record binding")
            note, outcome = markers.observe(packet["result"])
            check(outcome == t["outcome"], "reported outcome")
            if outcome not in sensors.FAULTS:
                close = "" if note["close"] is None else str(note["close"])
                check(close == t["close_step"], "first closure in two independent readings")
            unique[ref] = note
            flags = {s.split("=")[0] for s in t["milestones"].split()}
            label = progress.OBJECT[t["task"]] + "lifted"
            yield {
                **{k: t[k] for k in ("repeat", "task", "stage", "seed", "index", "record")},
                "panel": panel(t["stage"]),
                "outcome": outcome,
                "steps": t["steps"],
                **note,
                "lifted": label in flags,
            }
        if t["stage"] in analysis.TRAIN:
            saved = training[f"{t['repeat']}/{t['task']}"][t["version"]][t["index"]]
            check(saved == {"record": ref, **unique[ref]}, "identical preselection marker")


def confusion(rows, *, tasks=plan.SPEC.tasks, panels=("train", "validation", "test")):
    for task in tasks:
        for part in panels:
            sample = [x for x in rows if x["task"] == task and x["panel"] == part]
            sizes = Counter(t["status"] for t in sample)
            valid = [t for t in sample if t["status"] == "seen"]
            for field in SIGNALS:
                counts = Counter((x[field] is not None, x["lifted"]) for x in valid)
                yield {
                    "task": task,
                    "panel": part,
                    "marker": field,
                    "seen": sizes["seen"],
                    "missing": sizes["missing"],
                    "empty": sizes["empty"],
                    "tp": counts[True, True],
                    "fp": counts[True, False],
                    "fn": counts[False, True],
                    "tn": counts[False, False],
                }


def group(trials):
    panels = defaultdict(dict)
    for t in trials:
        if t["stage"] == "test":
            continue
        part = panel(t["stage"])
        key = int(t["repeat"]), t["task"], part, t["version"]
        index = int(t["index"])
        check(index not in panels[key], "distinct assigned start")
        panels[key][index] = t
    for (_, _, part, _), items in panels.items():
        check(set(items) == set(range(getattr(plan.SPEC, part))), "complete panel")
    return panels


def forecast_effects(panels, predictions):
    train = {(f["repeat"], f["id"]): f["verdict"] for f in predictions if f["panel"] == "train"}
    for f in predictions:
        if not f["n"]:
            continue
        i = int(f["repeat"])
        task, part = f["task"], f["panel"]
        first, second = [panels[i, task, part, f["id"] + "." + v] for v in ("0", "1")]
        report = progress.pairs(first, second, task)
        check(
            len(first) == int(f["n"])
            and report["success_gains"] == int(f["gains"])
            and report["success_losses"] == int(f["losses"]),
            "all V0/V1 pairs including missing measures",
        )
        yield {
            "repeat": i,
            **{k: f[k] for k in ("task", "arm", "id", "panel", "metric")},
            "kind": ("command" if f["metric"] in COMMANDS else "hand") if f["metric"] else "",
            "training_verdict": train[f["repeat"], f["id"]],
            **{k: f[k] for k in ("verdict", "n", "eligible")},
            **report,
        }


def compare(panels, choices):
    """Keep distinct arm assignments. Only already scheduled validation labels are read here."""
    for choice in choices:
        repeat, task = choice["repeat"], choice["task"]
        ordinary = choice["selected"]["native"]
        for rule, name in choice["selected"].items():
            if not name:
                check(not choice["options"], "empty comparison")
                n = plan.SPEC.validation
                empty = {
                    k: {"seed": k, "outcome": "interrupted", "milestones": ""} for k in range(n)
                }
                a = b = empty
            else:
                a = panels[repeat, task, "validation", ordinary]
                b = panels[repeat, task, "validation", name]
            report = progress.pairs(a, b, task)
            flag = progress.OBJECT[task] + "lifted"
            yield {
                "repeat": repeat,
                "task": task,
                "arm": choice["arm"],
                "rule": rule,
                "ordinary": ordinary,
                "candidate": name,
                "changed": ordinary != name,
                "n": len(b),
                "wins": sum(t["outcome"] == "success" for t in b.values()),
                "lifts": sum(
                    flag in {s.split("=")[0] for s in t["milestones"].split()} for t in b.values()
                ),
                **report,
            }


def recount(changes, contrast):
    result = {}
    for rule in markers.RULES:
        items = [x for x in changes if x["rule"] == rule]
        check(len(items) == 12, "one assignment per search arm")
        result[rule] = {
            k: sum(x[k] for x in items)
            for k in (
                "n",
                "changed",
                "wins",
                "lifts",
                "proposal_faults",
                "lifted_gains",
                "lifted_losses",
                "success_gains",
                "success_losses",
            )
        }
    signal = {}
    for subset in ("all", "hand", "command", "record", "audit", "prefix"):
        part = [r for r in contrast if subset in ("all", r["kind"], r["arm"])]
        signal[subset] = {}
        for stage in ("train", "validation"):
            selected = [x for x in part if x["panel"] == stage]
            met = [x for x in selected if x["training_verdict"] == "met"]
            signal[subset][stage] = {
                "paired": len(selected),
                "met_on_training": len(met),
                "also_met": sum(x["verdict"] == "met" for x in met),
                **{
                    name: sum(x[name + "_delta"] > 0 for x in met)
                    for name in ("grasped", "lifted", "success")
                },
            }
    return {"training_ties": result, "forecast_progress": signal}


def outputs(root, results=publish.OUT):
    receipt = evidence.chain(root, "test")
    selection = markers.prepare(root)
    check(selection == logs.read(markers.saved()), "published markers")
    trials = independent.table(results / "trials.csv")
    predictions = independent.table(results / "forecasts.csv")
    events = list(rows_for(root, trials, selection["readings"]))
    panels = group(trials)
    changes = list(compare(panels, selection["choices"]))
    paired = list(forecast_effects(panels, predictions))
    data = {
        "signals.csv": files.csv_bytes(events),
        "accuracy.csv": files.csv_bytes(list(confusion(events))),
        "mentions.csv": files.csv_bytes(origin.citations(results, trials)),
        "choices.csv": files.csv_bytes(changes),
        "effects.csv": files.csv_bytes(paired) if paired else b"",
    }
    summary = {
        "test": receipt,
        "decisions": logs.digest(selection),
        "trials": hashlib.sha256((results / "trials.csv").read_bytes()).hexdigest(),
        **recount(changes, paired),
        "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in data.items()},
    }
    return {**data, "summary.json": files.json_bytes(summary)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    if not args.without_git:
        markers.order()
        plan.history("test")
    independent.verify()
    data = outputs(args.root)
    if args.write:
        files.write(data, args.output)
    files.verify(data, args.output)
    print(logs.read(args.output / "summary.json")["training_ties"])


if __name__ == "__main__":
    main()
