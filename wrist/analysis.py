"""Prespecified estimates, proposal histories and motion checks for the wrist pilot."""

import ast
import csv
import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from evaluator import simulator as sim
from report import entry_feedback
from search import engine, logs, population
from study import analysis as base
from study import design, estimates, workflow

from . import capture, protocol

CONTRASTS = (("wrist", "phase"), ("wrist", "fresh"), ("phase", "fresh"))


def estimate(data):
    plan = data["manifest"]["identity"]["plan"]
    groups = plan["groups"]
    panels = plan["panels"][sim.PEG]
    rng = np.random.default_rng(protocol.BOOT_SEED)
    blocks = estimates.resample(rng, len(groups), design.BOOTSTRAP)
    layouts = {
        stage: estimates.resample(rng, len(panels[stage]), design.BOOTSTRAP)
        for stage in ("validation", "test")
    }
    methods = {}
    for arm in protocol.METHODS:
        jobs = [job for job in design.jobs(plan) if job.condition == arm]
        if [job.repetition for job in jobs] != list(range(1, len(groups) + 1)):
            raise ValueError("Missing or repeated search block")
        methods[arm] = base._method(data, jobs, panels, plan["checkpoints"], blocks, layouts)

    result = {}
    for left, right in CONTRASTS:
        pair = result[f"{left}-{right}"] = {}
        for key in ("test", "auc"):
            a, across = methods[left][key]
            b, bcross = methods[right][key]
            pair[key] = estimates.estimate(100 * (a - b), blocks, crossed=100 * (across - bcross))
        a, b = methods[left]["test"][0], methods[right]["test"][0]
        for label, threshold in (("any", 1), ("five", 5)):
            required = threshold / len(panels["test"])
            pair[label] = estimates.estimate(
                100.0 * ((a >= required).astype(int) - (b >= required).astype(int)), blocks
            )
    return result


def direct(source):
    """Count syntactically direct tracker calls in place. This does not imply use."""
    functions = [
        f for f in ast.parse(source).body if isinstance(f, ast.FunctionDef) and f.name == "place"
    ]
    if len(functions) != 1:
        raise ValueError("Expected exactly one placement function")
    return sum(
        1
        for node in ast.walk(functions[0])
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "track_peg"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "robot"
    )


def motion(before, after):
    """Compare actual commands. A longer trajectory with an identical prefix is separate."""
    a, b = before["episode"], after["episode"]
    if (
        a["seed"] != b["seed"]
        or a["layout_hash"] != b["layout_hash"]
        or a["reset_sensor_hash"] != b["reset_sensor_hash"]
        or a["state_hashes"][0] != b["state_hashes"][0]
    ):
        raise ValueError("Unmatched motion comparison")
    x, y = a["actions"], b["actions"]
    first = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), None)
    prefix = min(len(x), len(y)) if first is None else first
    if a["state_hashes"][: prefix + 1] != b["state_hashes"][: prefix + 1]:
        raise ValueError("Shared commands led to different states")
    tick = capture.verify_entry(before).tick
    return {
        "scene": a["seed"],
        "anchor_tick": tick,
        "change": first,
        "changed_from_placement": first is not None and tick is not None and first >= tick,
        "changed_before_placement": first is not None and (tick is None or first < tick),
        "length_only": first is None and len(x) != len(y),
        "before_lift": "lifted" in a["milestones"],
        "after_lift": "lifted" in b["milestones"],
        "before_win": a["outcome"] == "success",
        "after_win": b["outcome"] == "success",
    }


def _strip(job, history, request):
    """Independently remove the block. The recovered request must be the phase control."""
    if job.condition != capture.ARM or not capture.placement(request):
        return request
    prefix, block, signature = request["body"]["messages"][1]["content"].rsplit("\n\n", 2)
    if block != entry_feedback.text(capture.panel(job, history, request)):
        raise ValueError("Wrong camera evidence in request")
    recovered = json.loads(json.dumps(request))
    recovered["body"]["messages"][1]["content"] = prefix + "\n\n" + signature
    return recovered


def trace(root, job, selected):
    from dataclasses import replace

    path = root / "search" / job.key
    history, slots, changes, samples = [], [], [], []
    control = replace(job, condition="phase") if job.condition == capture.ARM else job
    for slot in range(1, job.slots + 1):
        folder = logs.folder(path, slot)
        row = logs.read(folder / "decision.json")
        request = logs.read(folder / "request.json")
        stripped = _strip(job, history, request)
        rebuilt = engine._request(path, control, history)
        if json.dumps(stripped) != json.dumps(rebuilt):
            raise ValueError("A request changed outside the placement paragraph")
        entry = capture.placement(request)
        added = entry and job.condition == capture.ARM
        anchor = request.get("edit", {}).get("anchor")
        parent = slots[anchor - 1] if anchor is not None else None
        observed = capture.panel(job, history, request) if entry else []
        local = []
        identity = {"job": job.key, "arm": job.condition, "rep": job.repetition, "slot": slot}
        for trial in row["trials"]:
            sample = capture.decode(trial[capture.FIELD])
            change = sample.change()
            scene = trial["seed"]
            record = logs.read(folder / f"{scene}.json")
            samples.append(
                {
                    **identity,
                    "scene": scene,
                    "tick": sample.tick,
                    "reason": sample.reason,
                    "y_mm": change[0] if change else None,
                    "z_mm": change[1] if change else None,
                    "lift": "lifted" in record["episode"]["milestones"],
                    "outcome": record["episode"]["outcome"],
                }
            )
            if entry:
                other = logs.read(logs.folder(path, anchor) / f"{scene}.json")
                local.append({**identity, "anchor": anchor, **motion(other, record)})
        changes.extend(local)
        calls = direct((folder / "program.py").read_bytes()) if row.get("policy") else 0
        elites = population.archive([*history, row], job.elite_size, rank_arrivals=True)
        slots.append(
            {
                **identity,
                "origin": row["origin"],
                "operation": row["operation"],
                "anchor": anchor,
                "allowed": request.get("edit", {}).get("allowed"),
                "parent_policy": parent["policy"] if parent else None,
                "status": row["status"],
                "policy": row.get("policy"),
                "placement": entry,
                "added": added,
                "observations": sum(v.reason == "measured" for v in observed),
                "request": row["request_sha256"],
                "phase_request": logs.digest(stripped),
                "extra_bytes": row["request_bytes"] - len(json.dumps(stripped["body"]).encode()),
                "input": row["usage"]["input"] if row["usage"] else None,
                "output": row["usage"]["output"] if row["usage"] else None,
                "attempts": row["simulator_calls"],
                "wins": row["successes"],
                "tracker_calls": calls,
                "new_tracker": bool(entry and calls and not parent["tracker_calls"]),
                "changed": sum(v["changed_from_placement"] for v in local),
                "preserved_lift": sum(v["before_lift"] and v["after_lift"] for v in local),
                "lost_lift": sum(v["before_lift"] and not v["after_lift"] for v in local),
                "gains": sum(v["after_win"] and not v["before_win"] for v in local),
                "losses": sum(v["before_win"] and not v["after_win"] for v in local),
                "retained": slot in elites,
                "selected": slot == selected,
            }
        )
        history.append(row)
    return slots, changes, samples


def describe(data, root):
    plan = data["manifest"]["identity"]["plan"]
    runs, slots, changes, samples, trials, checks = [], [], [], [], [], []
    for job in design.jobs(plan):
        key = job.key
        test = data["test"][key]
        choices = data["validation"][key]
        selected = test["slot"]
        if workflow.choose(choices["curve"]) != choices["selected"]:
            raise ValueError("Incorrect validation selection")
        rows, motions, frames = trace(root, job, selected)
        details = {"job": key, "arm": job.condition, "rep": job.repetition}
        for row in test["trials"]:
            trials.append(
                {
                    **details,
                    "slot": selected,
                    "scene": row["scene"],
                    "outcome": row["outcome"],
                    "steps": row["steps"],
                    "lift": "lifted" in row["events"],
                    "entered": "entered" in row["events"],
                }
            )
        for leader, item in zip(data["search"][key]["curve"], choices["curve"], strict=True):
            checks.append(
                {
                    **details,
                    "checkpoint": leader["checkpoint"],
                    "slot": leader["slot"],
                    "charged": leader["assigned"],
                    "executed": leader["executed"],
                    "tokens": leader["tokens"],
                    "search_wins": leader["wins"],
                    "validation_wins": item["wins"],
                    "selected": leader["checkpoint"] == test["checkpoint"],
                }
            )
        placements = [r for r in rows if r["placement"]]
        runs.append(
            {
                **details,
                "seed": job.seed,
                "order": plan["groups"][job.repetition - 1]["order"].index(job.condition) + 1,
                "founder_best": max(r["wins"] for r in rows[: plan["founders"]]),
                "best": max(r["wins"] for r in rows),
                "placements": len(placements),
                "requests_with_signal": sum(bool(r["observations"]) for r in placements),
                "augmented": sum(r["added"] for r in placements),
                "placed_motion_changed": sum(bool(r["changed"]) for r in placements),
                "placement_gains": sum(r["gains"] > r["losses"] for r in placements),
                "new_tracker_edits": sum(r["new_tracker"] for r in placements),
                "any_tracker": any(r["tracker_calls"] for r in rows),
                "checkpoint": test["checkpoint"],
                "slot": selected,
                "policy": test["policy"],
                "selected_tracker": bool(selected and rows[selected - 1]["tracker_calls"]),
                "validation": max(c["wins"] for c in choices["curve"]),
                "wins": test["wins"],
                "assigned": len(test["trials"]),
            }
        )
        slots.extend(rows)
        changes.extend(motions)
        samples.extend(frames)
    return {
        "runs": runs,
        "slots": slots,
        "motions": changes,
        "samples": samples,
        "trials": trials,
        "checkpoints": checks,
    }


def summarize(tables, data):
    out = {}
    for arm in protocol.METHODS:
        runs = [r for r in tables["runs"] if r["arm"] == arm]
        slots = [r for r in tables["slots"] if r["arm"] == arm]
        test = [r for r in tables["trials"] if r["arm"] == arm]
        out[arm] = {
            "wins": sum(r["wins"] for r in runs),
            "assigned": sum(r["assigned"] for r in runs),
            "outcomes": dict(Counter(r["outcome"] for r in test)),
            "any": sum(r["wins"] > 0 for r in runs),
            "five": sum(r["wins"] >= 5 for r in runs),
            "runs": len(runs),
            "any_placement": sum(r["placements"] > 0 for r in runs),
            "any_signal": sum(r["requests_with_signal"] > 0 for r in runs),
            "any_changed": sum(r["placed_motion_changed"] > 0 for r in runs),
            "any_gain": sum(r["placement_gains"] > 0 for r in runs),
            "any_validation": sum(r["validation"] > 0 for r in runs),
            "any_tracker": sum(r["any_tracker"] for r in runs),
            "selected_tracker": sum(r["selected_tracker"] for r in runs),
            "wins_with_tracker": sum(r["wins"] for r in runs if r["selected_tracker"]),
            "statuses": dict(Counter(r["status"] for r in slots)),
            "augmented": sum(r["added"] for r in slots),
            "input": sum(r["input"] or 0 for r in slots),
            "output": sum(r["output"] or 0 for r in slots),
            "added_bytes": sum(r["extra_bytes"] for r in slots),
        }
    return {
        "study": data["manifest"]["identity"]["id"],
        "registration": data["manifest"]["identity"]["registration"],
        "usage": base.costs(data),
        "stages": data["stages"],
        "dispatch": data["dispatch"],
        "timing_differences": data["timing_differences"],
        "methods": out,
        "contrasts": estimate(data),
    }


def write(data, root, folder):
    tables = describe(data, root)
    summary = summarize(tables, data)
    folder.mkdir(parents=True)
    for name, rows in tables.items():
        if rows:
            with (folder / f"{name}.csv").open("x", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print("Verified", len(tables["runs"]), "selections and", len(tables["trials"]), "assignments")


def export(data, out, *, verify):
    if verify:
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "report"
            write(data, protocol.ROOT, folder)
            if {p.name for p in out.iterdir()} != {p.name for p in folder.iterdir()} or any(
                (out / p.name).read_bytes() != p.read_bytes() for p in folder.iterdir()
            ):
                raise ValueError("Different results")
    else:
        write(data, protocol.ROOT, out)
