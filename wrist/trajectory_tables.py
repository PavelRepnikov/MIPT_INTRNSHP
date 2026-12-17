"""Verify the travel comparison against the public validation, deployment and edit tables."""

import hashlib
import json
import lzma

from search import logs

from . import audit_tables, check, trajectory
from .check import require


def parse(row):
    row["steps"] = int(row["steps"])
    for k in ("first_event", "tool_start", "updated_start"):
        i = row[k] = check.optional(row[k])
        require(i is None or 0 <= i <= row["steps"] - 5, "window extent")
    present = row["first_event"] is not None
    stage = row["best_stage"]
    require(stage in trajectory.STAGES if present else stage == "absent", "event stage")
    for method in ("tool", "updated"):
        start = row[method + "_start"]
        match = row[method + "_match"] = int(row[method + "_match"])
        any_flag = row[method + "_any"] = int(row[method + "_any"])
        require(0 <= match <= any_flag <= 1, "first and later flags")
        if any_flag:
            require(start is not None and present, "match coverage")
        if start is not None and present:
            first = row["first_event"]
            require((not match or start >= first) and (start != first or match), "first overlap")
    require((stage == "match") == bool(row["tool_any"]), "matched tool event")
    source = row["travel_source"]
    require(
        source in ("tip", "tool") if row["updated_start"] is not None else source == "absent",
        "travel source",
    )
    return row


def verify(root):
    folder = root / "trajectory"
    data = audit_tables.summary(folder)
    require(data["version"] == trajectory.version(), "measurement version")
    prior = {
        "deployment": {
            (r["policy"], r["scene"]): (r["outcome"], int(r["steps"]))
            for r in check.read(root / "deployment/results/trials.csv")
        },
        "validation": {
            (r["policy"], r["scene"]): (r["before"], int(r["before_steps"]))
            for r in check.read(root / "replication/results/comparisons.csv")
            if r["stage"] == "validation" and r["first"] == "True"
        },
    }
    for panel, expected in prior.items():
        rows = [parse(r) for r in check.read(folder / "results" / (panel + ".csv"))]
        cases = {(r["policy"], r["scene"]): (r["outcome"], r["steps"]) for r in rows}
        require(len(cases) == len(rows) and cases == expected, "recorded motion panel")
        require(data[panel] == trajectory.summarize(rows), "matched warning rates")
        if panel == "deployment":
            trajectory.check_baseline(rows, root)
    edits = check.read(folder / "results/requests.csv")
    original = check.read(root / "opportunity/results/requests.csv")
    for current, old in zip(edits, original, strict=True):
        require(
            all(current[k] == old[k] for k in ("job", "arm", "slot", "anchor", "first"))
            and current["tool"] == old["editable"]
            and 0 <= int(current["updated"]) <= 8,
            "panel exposure",
        )
    require(data["edits"] == trajectory.exposure_rates(edits), "edit coverage")
    digest = hashlib.sha256()
    elapsed = 0
    with lzma.open(folder / "readings.jsonl.xz", "rt") as f:
        for line, _ in zip(f, prior["validation"], strict=True):
            packet = json.loads(line)
            digest.update(logs.digest(packet).encode())
            elapsed += packet["elapsed_s"]
    require(
        digest.hexdigest() == data["validation_digest"] and elapsed == data["elapsed_s_sum"],
        "validation measurements",
    )
    return {"validation_motion_cases": len(prior["validation"])}
