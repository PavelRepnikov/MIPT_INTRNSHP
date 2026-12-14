"""An offline, read-only view of the paired assignments and their verified replay."""

import base64
import hashlib
import json
from pathlib import Path

from search import evaluation

TEMPLATE = Path(__file__).with_name("paired.html")


def _trial(row, measurement, lift=None):
    complete = row["status"] == "evaluated" and row["outcome"] not in evaluation.ERRORS
    return {
        "scene": row["scene"],
        "phase": row["phase"],
        "index": row["index"],
        "steps": row["steps"],
        "status": row["outcome"] or row["status"],
        "executed": bool(row["executed"]),
        "success": bool(row["success"]),
        "same": row["identical_actions"],
        "firstChange": row["first_change_step"],
        "lifted": "lifted" in row["milestones"].split(","),
        "entered": "entered" in row["milestones"].split(","),
        **(
            {"lift": {"step": lift["lift_step"], **lift["position"]}}
            if lift and lift["position"]
            else {}
        ),
        **(
            {
                "mm": measurement["nearest_mm"],
                "tick": measurement["closest_step"],
                "camera": bool(measurement["camera_contact"]),
                "finger": bool(measurement["finger_contact"]),
            }
            if complete
            else {}
        ),
    }


def render(output, summary, searches, trials, diagnostics, programs=None, *, lifts=None):
    if output.suffix != ".html":
        raise ValueError("Choose a new HTML file")
    observations = {(r["job"], r["index"], r["scene"]): r for r in diagnostics["observations"]}
    positions = {(p["job"], p["index"], p["scene"]): p for p in lifts or []}
    if lifts is not None and (
        positions.keys() != observations.keys() or len(lifts) != len(positions)
    ):
        raise ValueError("Lift and replay data differ in coverage")
    parents = []
    for row in searches:
        seed = int(row["job"].split("/")[1])
        sources = {
            index: item for (job, index), item in (programs or {}).items() if job == row["job"]
        }
        if programs is not None:
            for trial in trials:
                if trial["job"] == row["job"] and trial["policy"] != sources.get(
                    trial["index"], {}
                ).get("policy"):
                    raise ValueError("Source review differs from the scored program")
        parents.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "parent",
                        "decision",
                        "eligible",
                        "fresh",
                        "flagged",
                        "votes",
                        "failures",
                        "inconclusive_only",
                    )
                },
                "seed": seed,
                "programs": sources,
                "trials": [
                    _trial(
                        t,
                        observations.get((t["job"], t["index"], t["scene"])),
                        positions.get((t["job"], t["index"], t["scene"])),
                    )
                    for t in trials
                    if t["job"] == row["job"]
                ],
            }
        )
    data = {
        "parents": parents,
        "groups": summary["by_prediction"],
        "estimates": summary["estimates"],
        "paired": {k: summary["paired"][k] for k in ("episodes", "charged", "live_calls")},
        "design": summary["design_sha256"],
        "hasLifts": lifts is not None,
    }
    page = static_page(TEMPLATE, "__PAIRED_RESULTS__", data)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(page)


def static_page(path, marker, data):
    """Keep archived text in a data block and allow only the fixed viewer script."""
    text = json.dumps(data, allow_nan=False, separators=(",", ":"))
    for mark in "<>&":
        text = text.replace(mark, f"\\u{ord(mark):04x}")
    template = path.read_text()
    if template.count(marker) != 1 or template.count("<script>") != 1:
        raise ValueError("Expected one data block and one executable script")
    script = template.split("<script>")[1].split("</script>")[0]
    allowed = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return template.replace("__SCRIPT_HASH__", allowed).replace(marker, text)
