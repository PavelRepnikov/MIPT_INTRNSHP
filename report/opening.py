"""Audit the interrupted opening comparison against its separately charged verification."""

import argparse
import json
from pathlib import Path

from benchmarks import fixed_panel, peg_reobserve
from experiments import records
from search import logs

from .build import DATA
from .replay import fingerprint


def observed(primary, full):
    """Check all observable scores and missing-data bounds from the published summaries."""
    spec = json.loads(peg_reobserve.DESIGN.read_text())
    missing = primary["incomplete"]["missing"]
    if (
        missing != [{"program": "retry", "scene": 92}]
        or primary["design"] != full["design"]
        or full["design"] != logs.digest(spec)
        or full["contrasts"] != peg_reobserve.contrasts(full["cells"])
        or [r["scene"] for r in full["pairs"]] != peg_reobserve.SCENES
    ):
        raise ValueError("Unexpected design, missing observation or verification")
    groups = {name: [] for name in full["groups"]}
    for row in full["pairs"]:
        groups[row["group"]].append(row)
    for name, rows in groups.items():
        counts = {
            "layouts": len(rows),
            "original": sum(r["original"] for r in rows),
            "retry": sum(r["retry"] for r in rows),
            "changed": sum(r["first_changed_tick"] is not None for r in rows),
        }
        if counts != full["groups"][name]:
            raise ValueError("The opening strata changed")
    for index, name in enumerate(("original", "retry")):
        policy = spec["programs"][name]
        for data in (primary, full):
            cell = data["cells"][name]
            expect = [92] if data is primary and name == "retry" else []
            rows = [r for r in full["pairs"] if r["scene"] not in expect]
            if (
                cell["policy"] != policy
                or cell.get("missing", []) != expect
                or cell["episodes"] != len(peg_reobserve.SCENES)
                or cell["solved"] != [r["scene"] for r in rows if r[name]]
                or cell["actions"] != sum(r["steps"][index] for r in rows)
            ):
                raise ValueError("Unexpected score or cost in the opening comparison")
    if primary != fixed_panel._summarize(spec, primary["cells"], peg_reobserve.contrasts):
        raise ValueError("The opening comparison bounds changed")
    return primary["incomplete"]


def compare(runs, full):
    """Match the completed records with both the saved prefix and the independent replay."""
    incident = logs.read(DATA / "peg-reobserve-interruption.json")
    snapshot = runs / "interrupted" / "attempt-92"
    root = runs / "peg-reobserve"
    complete = runs / "peg-reobserve-verification"
    measured = logs.read(root / "results.json")
    primary = logs.read(DATA / "peg-reobserve-observed.json")
    bounds = observed(primary, full)
    if (
        incident["design"] != full["design"]
        or incident["evidence"] != fixed_panel._evidence(snapshot)
        or measured["evidence"] != fixed_panel._evidence(root)
        or primary != measured["results"]
        or not measured["partial_time"]
        or logs.read(snapshot / "retry" / "attempt.json")["seed"] != incident["scene"]
    ):
        raise ValueError("The opening measurement incident or evidence changed")
    prefix = commands = attempts = earlier = 0
    for name in ("original", "retry"):
        for scene in peg_reobserve.SCENES:
            path = Path(name, f"{scene}.json")
            if name == incident["program"] and scene == incident["scene"]:
                if (root / path).exists() or (snapshot / path).exists():
                    raise ValueError("A missing observation was filled in")
                continue
            record = logs.read(root / path)
            if fingerprint(record) != fingerprint(logs.read(complete / path)):
                raise ValueError(f"Opening verification diverged at {path}")
            actions = len(record["episode"]["actions"])
            if (snapshot / path).exists():
                if records.file_hash(snapshot / path) != records.file_hash(root / path):
                    raise ValueError(f"Original trial changed on resume at {path}")
                earlier += actions
                prefix += 1
            commands += actions
            attempts += 1
    if (
        prefix != incident["completed"]
        or earlier != incident["commands"]
        or attempts != bounds["completed"]
        or commands != sum(c["actions"] for c in primary["cells"].values())
    ):
        raise ValueError("Incomplete opening measurement audit")
    return {
        "episodes": bounds["charged"],
        "commands": commands,
        "active_s": measured["session_s"] + incident["seconds_since_checkpoint"],
        "ik_calls": None,
    }


def check_full(root):
    """Reconstruct the strata and every command and state digest from the full panel."""
    saved = logs.read(root / "results.json")
    result = saved["results"]
    full = {**result, **peg_reobserve.audit(root, result)}
    if saved["evidence"] != fixed_panel._evidence(root) or full != logs.read(
        DATA / "peg-reobserve.json"
    ):
        raise ValueError("The opening measurement comparison changed")
    return full


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args()
    full = check_full(args.runs / "peg-reobserve-verification")
    stats = compare(args.runs, full)
    count = stats["episodes"] - 1
    commands = stats["commands"]
    print(f"Matched {count} episodes, {commands} actions and {count + commands} state hashes")
