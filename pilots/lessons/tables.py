"""Derive assignment-level observations from sealed search, selection and test journals."""

import hashlib

import numpy as np

from discovery import collect, evolution, results, sensors
from discovery import contrast as changes
from discovery.design import STAGES, check
from search import logs

from . import contrast, journal, plan


def labels(stage, data):
    if stage in ("prefix", "fork"):
        return {v["name"]: v["train"] for _, v in evolution.variants(data["rows"].values())}
    return data["validation" if stage == "validation" else "outcomes"]


def difference(a, b):
    """Distinguish different commands from an extra suffix and from missing executions."""
    if a is None or b is None:
        return "unavailable", None
    step = collect.first_difference(a, b)
    if step is None:
        return "same", None
    return ("changed" if step < min(len(a), len(b)) else "length_only"), step


def inspect(packet, task, expected):
    result = packet and packet["result"]
    ep = result["episode"] if result else {}
    actions = ep.get("actions")
    steps = len(actions or ())
    flags = ep.get("milestones", {})
    notes = result.get("notes") if result else None
    check(set(flags) <= set(results.FLAGS[task]), "post-hoc event names")
    check(ep.get("outcome", "interrupted") == expected["result"], "sealed outcome")
    check(steps == expected.get("steps", steps), "training length")
    return (
        actions,
        notes,
        {
            "outcome": expected["result"],
            "steps": steps,
            "milestones": " ".join(f"{e}={flags[e]}" for e in results.FLAGS[task] if e in flags),
            "probe": (notes or {}).get("status", ""),
            "readings": len((notes or {}).get("events", [])),
            **results.diagnostics(result),
            "motion_sha256": hashlib.sha256(np.asarray(actions, dtype="<f4").tobytes()).hexdigest()
            if ep
            else "",
            "record": logs.digest(packet) if packet else "",
        },
    )


def assignments(root, repeat, task, stage):
    """One row per assignment including reused outcomes. Verify the actual episode order."""
    base = journal.folder(root, repeat)
    seal = journal.stage(base, stage, task)
    train = stage in ("prefix", "fork")
    rows = seal["data"]["rows"] if train else journal.proposals(base, task)
    versions = {v["name"]: v for _, v in evolution.variants(rows.values())}
    panel = "train" if train else stage
    starts = logs.read(base / "manifest.json")["panels"][task][panel]
    data, summary = seal["data"], seal["summary"]
    seen = set()
    commands = unavailable = total = 0
    head = seal["previous"]
    references = {}
    for label, trials in labels(stage, data).items():
        name = data["selected"][label] if stage == "test" else label
        policy = versions[name]["policy"] if name is not None else ""
        family = name.split(".")[0] if name else None
        row = rows[family] if name else None
        prediction = row.get("reuse", {}).get("prediction") if row and train else None
        arm = label if stage == "test" else row["arm"]
        records = []
        for i, (seed, trial) in enumerate(zip(starts, trials, strict=True)):
            packet = (
                logs.read(journal.episode_path(base, stage, task, policy, seed)) if policy else None
            )
            actions, notes, item = inspect(packet, task, trial)
            if packet:
                bound = packet["binding"]
                check(
                    (bound["seed"], bound["policy"], bound["stage"], bound["task"])
                    == (seed, policy, stage, task),
                    "record identity",
                )
                total += 1
                records.append(item["record"])
            fresh = bool(packet and item["record"] not in seen)
            if fresh:
                seen.add(item["record"])
                commands += item["steps"]
                unavailable += actions is None
            change, tick = "", None
            if stage != "test" and len(row["versions"]) >= 2:
                key = family, seed
                if versions[name]["v"] == 0:
                    references[key] = actions
                elif versions[name]["v"] == 1:
                    change, tick = difference(references.pop(key), actions)
                    if train:
                        check(tick == row["first_move_diff"][0][i], "same command difference")
            reading = None
            if prediction and versions[name]["v"] in (0, 1):
                reading = contrast.reading(prediction["metric"], trial, notes)
            yield {
                "repeat": repeat,
                "task": task,
                "stage": stage,
                "arm": arm,
                "assignment": label,
                "version": name or "",
                "index": i,
                "seed": seed,
                "first_use": fresh,
                "v1_difference": change,
                "v1_step": tick,
                "forecast_measure": reading,
                "policy": policy,
                **item,
            }
        if policy:
            head = logs.digest([head, label, policy, records])
    check(not references, "all within-family references used")
    check(head == summary["episodes_digest"], "ledger order")
    check(
        (total, len(seen), commands, unavailable)
        == tuple(summary[k] for k in ("assigned", "distinct", "commands", "interrupted")),
        "stage accounting",
    )


def trials(root):
    journal.receipt(root)
    return [
        item
        for repeat in journal.REPEATS
        for task in plan.SPEC.tasks
        for stage in STAGES
        for item in assignments(root, repeat, task, stage)
    ]


def paired(a, b):
    check(
        [(x["index"], x["seed"]) for x in a] == [(x["index"], x["seed"]) for x in b],
        "matching conditions",
    )
    return changes.compare(
        *([{"result": x["outcome"], "steps": x["steps"]} for x in panel] for panel in (a, b)),
        diff=[x["v1_step"] for x in b],
    )


def forecasts(a, b, prediction):
    observed = [(x["forecast_measure"], y["forecast_measure"]) for x, y in zip(a, b, strict=True)]
    expected = {key: prediction[key] for key in ("metric", "direction")}
    check(contrast.verdict(expected, observed) == prediction, "regenerate model forecast verdict")


def summarize(items):
    return {
        "assignments": len(items),
        "assigned": sum(bool(x["record"]) for x in items),
        "steps_if_separate": sum(x["steps"] for x in items),
        "distinct": sum(x["first_use"] for x in items),
        "interrupted": sum(x["first_use"] and x["outcome"] == "interrupted" for x in items),
        "commands": sum(x["steps"] for x in items if x["first_use"]),
        "success": sum(x["outcome"] == "success" for x in items),
        "fault": sum(x["outcome"] in sensors.FAULTS for x in items),
    }
