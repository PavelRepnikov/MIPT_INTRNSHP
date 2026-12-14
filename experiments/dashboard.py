"""Generate a read-only local dashboard. No server, network or candidate code."""

import json
import tempfile
from pathlib import Path

from evaluator import simulator as sim
from search import logs

from . import records

TEMPLATE = Path(__file__).with_name("dashboard.html")
MARKER = "<!-- planner-experiment-snapshot v1 -->"


def _fields(row, names):
    return {name: row[name] for name in names.split()}


def _progress(root, job):
    """Include public stage counts only. Unfinished batches receive zero credit."""
    history = logs.read(root / "searches" / job["key"] / "checkpoint.json")["history"]
    return [
        {
            **_fields(row, "slot parent operation status successes"),
            "reached": sum(
                "place" in trial["feedback"]["diagnosis"]["reached"] for trial in row["trials"]
            )
            if row["status"] == "evaluated"
            else None,
        }
        for row in history
    ]


def _job(job, layouts, programs):
    """Only embed report fields. Raw trials include private evaluator measurements."""
    row = _fields(job, "task method seed selected_at validation_rate research_rate auc")
    row["research"] = _fields(job["research"], "slot successes episodes")
    panel = job["research"]
    policy = panel["policy"]
    row["program"] = programs.setdefault(policy, len(programs) + 1) if policy else None
    solved = {t["seed"] for t in panel["trials"] if t["feedback"]["outcome"] == "success"}
    scored = panel["status"] not in ("empty", "interrupted")
    row["scores"] = [int(s in solved) if scored else None for s in layouts]
    if sum(s or 0 for s in row["scores"]) != panel["successes"]:
        raise ValueError(f"Research scoring mismatch in {job['key']}")
    row["cost"] = _fields(
        job["usage"], "search_calls validation_calls research_calls input_tokens output_tokens"
    )
    row["curve"] = [
        {
            **_fields(point, "checkpoint charged tokens best search_rate"),
            **_fields(point["validation"], "slot successes episodes"),
        }
        for point in job["curve"]
    ]
    row["edits"] = [
        _fields(d, "slot parent phase eligible flagged allowed redirected votes draw")
        for d in job["decisions"]
    ]
    if "lineage" in job:
        row["lineage"] = [
            _fields(
                item,
                "slot parent changed hold_tick grip_fraction settle_tick shortfall_fraction successes",
            )
            for item in job["lineage"]
        ]
    if "variants" in job:
        row["variants"] = [
            _fields(item, "slot episodes successes reached carried stable_failures")
            for item in job["variants"]
        ]
    return row


def snapshot(parent):
    runs = []
    for item in reversed(records.history(parent)):
        path = Path(item["path"])
        manifest = logs.read(path / "manifest.json")
        spec = manifest["spec"]
        row = _fields(item, "id mode created finished proposals total")
        row["commit"] = (item["commit"] or "")[:7]
        row["dirty"] = manifest["git"]["dirty"]
        row["hypothesis"] = spec["hypothesis"]
        row["baseline"] = spec["baseline"]
        row["methods"] = spec["methods"]
        row["seeds"] = spec["seeds"]
        row["tasks"] = {
            task: {p: len(panels[p]) for p in ("search", "validation", "research")}
            for task, panels in spec["tasks"].items()
        }
        row["kind"] = (
            "Numerical search"
            if spec.get("peg_start")
            else "Fixed grid"
            if item["mode"] == "local"
            else "Recorded search"
            if item["mode"] == "recorded"
            else "Model search"
        )
        row["budget"] = _fields(manifest["plan"]["budget"], "searches episodes live_calls")
        if item["finished"]:
            _, result = records.results(path)
            note = records.conclusion(path, result)
            row["finding"] = note["finding"] if note else None
            row["layouts"] = {task: p["research"] for task, p in spec["tasks"].items()}
            # Use local program numbers to identify repeated selections without publishing code.
            programs = {}
            row["jobs"] = [_job(j, row["layouts"][j["task"]], programs) for j in result["jobs"]]
            if spec["mode"] == "live" and spec["methods"] == ["phase"]:
                for data, job in zip(row["jobs"], result["jobs"], strict=True):
                    data["progress"] = _progress(path, job)
                    data["has_clearance"] = job["task"] != sim.ASSEMBLY
                    for edit, decision in zip(data["edits"], job["decisions"], strict=True):
                        edit["failures"] = decision["failures"]["place"]
            row["intervals"] = {
                task: {
                    method: {
                        "score": group["research_rate"]["ci95"],
                        "difference": group["paired"]["research_rate"]["ci95"]
                        if "paired" in group
                        else None,
                    }
                    for method, group in methods.items()
                }
                for task, methods in result["statistics"].items()
            }
            row["cost"] = _fields(
                result["usage"],
                "search_calls validation_calls research_calls live_calls interrupted steps",
            )
            row["active_s"] = result.get("active_s")
            row["partial_time"] = result.get("partial_time", False)
        runs.append(row)
    if not runs:
        raise ValueError(f"No experiment manifests found under {parent}")
    return runs


def render(parent, output=None):
    """Replace only a previous generated dashboard and never an arbitrary HTML file."""
    path = output or parent / "index.html"
    if path.suffix.lower() != ".html":
        raise ValueError("Choose an .html dashboard path")
    template = TEMPLATE.read_text()
    if path.exists() and (
        path.resolve() == TEMPLATE.resolve() or MARKER not in path.read_text()[:100]
    ):
        raise FileExistsError(path)
    data = json.dumps(snapshot(parent), allow_nan=False, separators=(",", ":"))
    # A user-written hypothesis or conclusion must not terminate the JSON script.
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    page = template.replace("__EXPERIMENTS__", data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / "snapshot.html"
        pending.write_text(page, encoding="utf-8")
        pending.replace(path)
    return path
