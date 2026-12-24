"""Recover a selected controller without executing any candidate or contacting a model."""

import csv
from fractions import Fraction

from evaluator import sandbox
from evaluator import simulator as sim
from search import logs, numeric, program

from . import config, records


def from_journal(root, key):
    """Read a verified job while the caller holds the experiment lock."""
    manifest, result = records.results(root)
    job = next((j for j in result["jobs"] if j["key"] == key), None)
    if job is None or key != f"{job['task']}/{job['seed']}/{job['method']}":
        raise ValueError("Choose a task/seed/method listed in the experiment plan")
    if key not in {j.key for j in config.build(manifest["spec"]).jobs}:
        raise ValueError("Job does not match the recorded plan")
    panel = job["research"]
    if panel["slot"] is None:
        raise ValueError("This job selected no controller")
    search = root / "searches" / key
    source = sandbox.load_source(logs.folder(search, panel["slot"]) / "program.py")
    if sandbox.identifier(source) != panel["policy"]:
        raise ValueError("Selection differs from the saved source")
    return job, source


def _rows(path, key):
    with path.open(newline="") as stream:
        return [
            row
            for row in csv.DictReader(stream)
            if f"{row['task']}/{row['seed']}/{row['method']}" == key
        ]


def _one(rows, kind):
    if len(rows) != 1:
        raise ValueError(f"Expected exactly one {kind} for the selected job")
    return rows[0]


def reconstruct(slot):
    """Rebuild one published local proposal from its four validated parameters."""
    settings = {
        "perceive": int(slot["hold_tick"]),
        "grasp": float(slot["grip_fraction"]),
        "transport": int(slot["settle_tick"]),
        "place": float(slot["shortfall_fraction"]),
    }
    code = program.validate(numeric.proposal(settings)["source"]).source
    if sandbox.identifier(code) != slot["policy"]:
        raise ValueError("Reconstructed source differs from the published controller")
    return code


def from_tables(table, key):
    """Rebuild the winning numerical program from the pinned input and published settings."""
    if not table.name.endswith("-runs.csv"):
        raise ValueError("Choose an experiment directory or a published numerical *-runs.csv")
    stem = table.name.removesuffix("runs.csv")
    try:
        job = _one(_rows(table, key), "run")
        if job["task"] != sim.PEG or not job["program"]:
            raise ValueError("Expected a numerical peg controller")
        points = _rows(table.with_name(stem + "checkpoints.csv"), key)
        if (
            not points
            or len({p["checkpoint"] for p in points}) != len(points)
            or sum(int(p["episodes"]) for p in points) != int(job["charged_validation"])
            or max(int(p["checkpoint"]) for p in points) != int(job["proposals"])
        ):
            raise ValueError("Missing or repeated validation checkpoints")
        best = min(
            points,
            key=lambda p: (
                -Fraction(int(p["successes"]), int(p["episodes"])),
                int(p["checkpoint"]),
            ),
        )
        if best["checkpoint"] != job["checkpoint"] or best["slot"] != job["program"]:
            raise ValueError("The selection differs from the best validation checkpoint")
        history = _rows(table.with_name(stem + "lineage.csv"), key)
        slot = _one([p for p in history if p["slot"] == job["program"]], "proposal")
        code = reconstruct(slot)
        if slot["policy"] != job["policy"]:
            raise ValueError("Reconstructed source differs from the published controller")
    except (KeyError, TypeError, ZeroDivisionError, csv.Error) as exc:
        raise ValueError("Invalid numerical experiment tables") from exc
    return code


def export(root, key, output):
    if output.suffix != ".py":
        raise ValueError("Choose a new .py output file")
    if root.is_dir():
        with logs.locked(root):
            _, source = from_journal(root, key)
    else:
        source = from_tables(root, key)
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("xb") as file:
        file.write(source)
    return sandbox.identifier(source)
