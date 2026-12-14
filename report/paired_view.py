"""An offline, read-only view of the paired assignments and their verified replay."""

import json
from pathlib import Path

from search import evaluation

TEMPLATE = Path(__file__).with_name("paired.html")


def _trial(row, measurement):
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


def render(output, summary, searches, trials, diagnostics):
    if output.suffix != ".html":
        raise ValueError("Choose a new HTML file")
    observations = {(r["job"], r["index"], r["scene"]): r for r in diagnostics["observations"]}
    parents = []
    for row in searches:
        seed = int(row["job"].split("/")[1])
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
                "trials": [
                    _trial(t, observations.get((t["job"], t["index"], t["scene"])))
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
    }
    text = json.dumps(data, allow_nan=False, separators=(",", ":"))
    for mark in "<>&":
        text = text.replace(mark, f"\\u{ord(mark):04x}")
    page = TEMPLATE.read_text().replace("__PAIRED_RESULTS__", text)
    with output.open("x") as stream:
        stream.write(page)
