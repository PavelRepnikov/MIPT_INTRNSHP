"""Build the standalone paired-search explorer from the two table releases."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from search import logs
from study import design, register, rehearsal

from . import main_videos, standalone
from .evidence import _PRIVATE

TEMPLATE = Path(__file__).with_name("explorer.html")
LETTERS = dict(zip(design.METHODS, "ABCDE", strict=True))


def _rows(folder, name):
    with (folder / f"{name}.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def _json(folder, name):
    return json.loads((folder / f"{name}.json").read_text())


def _attach(result, diag, root):
    """Treat proposed code as text. Never execute it in Python or the viewer."""
    plan = logs.read(root / "manifest.json")["identity"]["plan"]
    jobs = result["jobs"]
    if {j.key for j in design.jobs(plan)} != set(jobs):
        raise ValueError("Mismatched policy journal")
    sources = {}
    for key, job in jobs.items():
        if [int(s["slot"]) for s in job["slots"]] != list(range(1, plan["slots"] + 1)):
            raise ValueError("Missing or repeated proposal")
        for slot in job["slots"]:
            folder = logs.folder(root / "search" / key, int(slot["slot"]))
            policy = slot["policy"]
            proposal = logs.read(folder / "decision.json")
            if policy != (proposal.get("policy") or "") or proposal["status"] != slot["status"]:
                raise ValueError("Inconsistent proposal")
            slot.update(changed=proposal.get("changed") or [], trials=[])
            path = folder / "program.py"
            if not path.exists():
                if slot["status"] in ("failed", "evaluated"):
                    raise ValueError("Missing evaluated program")
                continue
            raw = sandbox.load_source(path)
            if sandbox.identifier(raw) != policy or _PRIVATE.search(raw):
                raise ValueError("Wrong or private policy source")
            sources[policy] = raw.decode("utf-8")
    result["sources"] = sources
    if (diag / "rejections.csv").is_file():
        for r in _rows(diag, "rejections"):
            jobs[r["job"]]["slots"][int(r["slot"]) - 1]["rejection"] = r["message"]
    for r in _rows(diag, "search_trials"):
        slot = jobs[r["job"]]["slots"][int(r["slot"]) - 1]
        slot["trials"].append(
            [
                r[k]
                for k in (
                    "scene",
                    "outcome",
                    "steps",
                    "first",
                    "reason",
                    "lift",
                    "arrival",
                    "clearance",
                    "exception",
                )
            ]
        )
    for key, job in jobs.items():
        panel = plan["panels"][job["task"]]["search"]
        for slot in job["slots"]:
            if [int(t[0]) for t in slot["trials"]] != panel:
                raise ValueError(f"Missing search assignment for {key}")


def _motion(jobs, folder):
    """Attach the verified outcome of the edit, including retries, to its original request."""
    keys = {
        (key, slot["slot"])
        for key, job in jobs.items()
        for slot in job["slots"]
        if job["task"] == sim.PEG and slot["eligible"] == "True"
    }
    by_edit = defaultdict(list)
    for r in _rows(folder, "layouts"):
        by_edit[r["job"], r["slot"]].append(r)
    if set(by_edit) != keys:
        raise ValueError("Unexpected physical replay cohort")
    for edit in _rows(folder, "edits"):
        k = (edit["job"], edit["slot"])
        if k not in keys:
            raise ValueError("Duplicate or unknown physical replay")
        keys.remove(k)
        slots = jobs[k[0]]["slots"]
        i, a, end = (int(edit[f]) - 1 for f in ("slot", "anchor", "last_slot"))
        if not 0 <= a < i <= end < len(slots):
            raise ValueError("Invalid physical replay indices")
        child = slots[i]
        panel = by_edit[k]
        if (
            slots[a]["policy"] != edit["parent_policy"]
            or child["anchor"] != edit["anchor"]
            or child["status"] != edit["first_status"]
            or slots[end]["status"] != edit["last_status"]
            or any(
                t["operation"] != "repair" or t["anchor"] != child["anchor"]
                for t in slots[i + 1 : end + 1]
            )
            or [r["scene"] for r in panel] != [t[0] for t in child["trials"]]
            or any(
                r["anchor"] != edit["anchor"] or r["last_slot"] != edit["last_slot"] for r in panel
            )
            or [r["parent_outcome"] for r in panel] != [t[1] for t in slots[a]["trials"]]
            or [r["child_outcome"] or "unattempted" for r in panel]
            != [t[1] for t in slots[end]["trials"]]
        ):
            raise ValueError("Physical replay does not match the proposals and search panels")
        child["motion"] = {
            "end": edit["last_slot"],
            "observations": [
                [
                    r[v]
                    for v in (
                        "scene",
                        "offered_mm",
                        "shift",
                        "parent_gap_mm",
                        "child_gap_mm",
                        "parent_camera",
                        "child_camera",
                    )
                ]
                for r in panel
            ],
        }
    if keys:
        raise ValueError("Missing physical replay")


def assemble(reg, diag, *, videos=None, ranking=None, journal=None):
    info = _json(reg, "summary")
    extra = _json(diag, "diagnostics")
    if info["study"] != extra["study"]:
        raise ValueError("Mixed study tables")
    result = {
        "study": info["study"],
        "usage": info["usage"],
        "contrasts": info["contrasts"],
        "counts": info["methods"],
        "methods": LETTERS,
        "health": extra["usage_by_stage"],
        "selections": extra["methods"],
        "panels": {},
        "jobs": {},
        "pairs": {},
    }
    jobs = result["jobs"]
    for row in _rows(reg, "searches"):
        job = {
            k: row[k]
            for k in (
                "job",
                "task",
                "method",
                "seed",
                "repetition",
                "checkpoint",
                "slot",
                "policy",
                "wins",
                "assigned",
            )
        }
        job.update(curves=[], slots=[], test=[])
        jobs[row["job"]] = job
    for row in _rows(diag, "lineages"):
        jobs[row["job"]]["path"] = {
            k: row[k]
            for k in ("lineage", "origin", "comparison", "founder_wins", "final_search_wins")
        }
    for row in _rows(reg, "proposals"):
        jobs[row["job"]]["slots"].append(
            {
                k: row[k]
                for k in (
                    "slot",
                    "operation",
                    "parent",
                    "anchor",
                    "allowed",
                    "status",
                    "successes",
                    "eligible",
                    "flag",
                    "redirected",
                    "origin",
                    "policy",
                    "simulator_calls",
                    "recovered",
                    "lost",
                )
            }
        )
    for row in _rows(reg, "curves"):
        jobs[row["job"]]["curves"].append(
            {
                k: row[k]
                for k in (
                    "checkpoint",
                    "slot",
                    "wins",
                    "search_rate",
                    "validation_rate",
                    "tokens",
                    "selected",
                )
            }
        )
    shapes = {(r["task"], r["scene"]): r["shape"] for r in _rows(diag, "test_layouts")}
    for row in _rows(reg, "panels"):
        if row["panel"] != "test":
            continue
        jobs[row["job"]]["test"].append(
            [
                row["scene"],
                row["outcome"],
                int(row["steps"]),
                json.loads(row["events"]),
                shapes[(row["task"], row["scene"])],
            ]
        )
    for key, job in jobs.items():
        path = result["panels"].setdefault(job["task"], {}).setdefault(job["repetition"], {})
        path[job["method"]] = key
        if sum(r[1] == "success" for r in job["test"]) != int(job["wins"]) or len(
            job["test"]
        ) != int(job["assigned"]):
            raise ValueError("Inconsistent layout panel")
    for row in _rows(diag, "pairs"):
        key = "/".join(row[k] for k in ("task", "repetition", "left", "right"))
        result["pairs"][key] = {
            k: row[k]
            for k in ("reason", "first_difference", "left_only", "right_only", "both", "neither")
        }
    if journal:
        _attach(result, diag, journal)
        if info["study"] == design.ID:
            _motion(jobs, reg.parent / "mechanics")
    if videos:
        main_videos.verify(videos, info["examples"])
        result["clips"] = logs.read(videos / "index.json")["examples"]
    if ranking:
        result["followup"] = _json(ranking, "summary")["contrasts"]
    if info["study"] != rehearsal.ID and not (videos and ranking and journal):
        raise ValueError("A published explorer requires videos, development comparison and journal")
    return result


def page(data):
    return standalone.page(TEMPLATE.read_text(), data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Contains registered, diagnostics and videos")
    parser.add_argument("--ranking", type=Path)
    parser.add_argument("--journal", type=Path, default=register.ROOT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    base = args.directory
    videos = base / "videos"
    doc = page(
        assemble(
            base / "registered",
            base / "diagnostics",
            videos=videos if videos.exists() else None,
            ranking=args.ranking,
            journal=args.journal,
        )
    )
    output = base / "index.html"
    if args.verify:
        if doc != output.read_text():
            raise ValueError("Rendered content differs")
    else:
        with output.open("x") as stream:
            stream.write(doc)
    print(output)


if __name__ == "__main__":
    main()
