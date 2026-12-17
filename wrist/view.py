"""Assemble the offline comparison from checksummed sources, recordings and scored tables."""

import argparse
import ast
import csv
import difflib
import json
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from report import evidence, standalone
from search import logs, program

from . import check, geometry, movies, probe, protocol, tip_note

TEMPLATE = Path(__file__).with_name("explorer.html")


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def summary(folder):
    return json.loads((folder / "summary.json").read_text())


def integer(v):
    return int(v) if v else None


def safe(text):
    if evidence._PRIVATE.search(text.encode()):
        raise ValueError("Check content before publication")
    return text


def attach_source(root, row, sources):
    folder = logs.folder(root / "search" / row["job"], int(row["slot"]))
    decision = logs.read(folder / "decision.json")
    policy = row["policy"]
    if decision.get("policy", "") != policy or row["status"] != decision["status"]:
        raise ValueError("Different proposal identity")
    path = folder / "program.py"
    if path.exists():
        raw = sandbox.load_source(path)
        if sandbox.identifier(raw) != policy:
            raise ValueError("Changed source")
        sources[policy] = safe(program.definitions(raw).decode("utf-8"))
    elif row["status"] == "duplicate":
        from .tabulate import duplicate

        sources[policy] = safe(program.definitions(duplicate(folder)).decode("utf-8"))
    elif row["status"] in ("failed", "evaluated"):
        raise ValueError("Missing evaluated code")
    request = logs.read(folder / "request.json")
    if logs.digest(request) != row["request"]:
        raise ValueError("Different request")
    added = row["added"] == "True"
    paragraph = ""
    if added:
        paragraph = safe(request["body"]["messages"][1]["content"].rsplit("\n\n", 2)[1])
    return {
        "note": safe(decision["diagnostic"]),
        "paragraph": paragraph,
        "parent": decision["parent"],
        "phases": decision.get("changed", []),
    }


def placement_range(text):
    (fn,) = [
        f for f in ast.parse(text).body if isinstance(f, ast.FunctionDef) and f.name == "place"
    ]
    return [fn.lineno - 1, fn.end_lineno]


def patch(job, sources):
    """Show the actual accepted edit, even when the most recent attempt was rejected."""
    slots = job["slots"]
    for s in slots:
        if s["anchor"] and s["policy"] in sources:
            parent = slots[s["anchor"] - 1]
            before = sources[parent["policy"]].splitlines()
            after = sources[s["policy"]].splitlines()
            s["patch"] = "\n".join(
                difflib.unified_diff(
                    before, after, f"slot {parent['slot']}", f"slot {s['slot']}", lineterm="", n=2
                )
            )


def base(plan, root, results, detail):
    info, sources = summary(results), {}
    groups = [
        {"rep": g["repetition"], "seed": g["seed"], "order": g["order"]} for g in plan["groups"]
    ]
    jobs = {}
    for row in rows(results / "runs.csv"):
        key = row["job"]
        if key in jobs:
            raise ValueError("Repeated job")
        job = {k: integer(row[k]) for k in ("checkpoint", "slot", "validation", "wins")}
        job.update(slots=[], checks=[], test=[], arm=row["arm"], key=key)
        groups[int(row["rep"]) - 1][row["arm"]] = jobs[key] = job
    for row in rows(detail / "paths.csv"):
        jobs[row["job"]].update(
            path=list(map(int, row["path"].split())),
            writer=integer(row["writer"]),
            author=row["author"],
        )
    for row in rows(detail / "first.csv"):
        if row["arm"] == "wrist":
            groups[int(row["rep"]) - 1].update(
                first=integer(row["first"]), reason=row["difference"]
            )
    for row in rows(results / "slots.csv"):
        items = jobs[row["job"]]["slots"]
        if len(items) + 1 != int(row["slot"]):
            raise ValueError("Misaligned slot")
        items.append(
            {
                **{k: row[k] for k in ("origin", "operation", "allowed", "status", "policy")},
                **{
                    k: integer(row[k])
                    for k in (
                        "slot",
                        "anchor",
                        "observations",
                        "input",
                        "output",
                        "attempts",
                        "wins",
                        "tracker_calls",
                        "changed",
                        "preserved_lift",
                        "lost_lift",
                        "gains",
                        "losses",
                    )
                },
                "retained": row["retained"] == "True",
                "introduced": row["new_tracker"] == "True",
                "samples": {},
                "motions": {},
                **attach_source(root, row, sources),
            }
        )
    for name in ("samples", "motions"):
        file = results / (name + ".csv")
        if not file.exists():
            continue
        for row in rows(file):
            slot = jobs[row["job"]]["slots"][int(row["slot"]) - 1]
            scene = row["scene"]
            if scene in slot[name]:
                raise ValueError("Repeated trace")
            if name == "samples":
                slot[name][scene] = [
                    integer(row["tick"]),
                    row["reason"],
                    *[float(row[k]) if row[k] else None for k in ("y_mm", "z_mm")],
                    row["lift"] == "True",
                    row["outcome"],
                ]
            else:
                slot[name][scene] = [
                    integer(row["change"]),
                    row["length_only"] == "True",
                    row["changed_before_placement"] == "True",
                ]
    for row in rows(results / "checkpoints.csv"):
        jobs[row["job"]]["checks"].append(
            {
                "stop": int(row["checkpoint"]),
                "slot": integer(row["slot"]),
                "wins": int(row["validation_wins"]),
                "selected": row["selected"] == "True",
            }
        )
    for row in rows(results / "trials.csv"):
        jobs[row["job"]]["test"].append(
            [
                int(row["scene"]),
                row["outcome"],
                int(row["steps"]),
                row["lift"] == "True",
                row["entered"] == "True",
            ]
        )
    panels = plan["panels"][sim.PEG]
    for g in groups:
        for arm in protocol.METHODS:
            job = g[arm]
            patch(job, sources)
            if (
                len(job["slots"]) != plan["slots"]
                or [t[0] for t in job["test"]] != panels["test"]
                or sum(t[1] == "success" for t in job["test"]) != job["wins"]
                or [c["stop"] for c in job["checks"]] != plan["checkpoints"]
            ):
                raise ValueError("Panel order or coverage mismatch")
    return {
        "groups": groups,
        "sources": sources,
        "ranges": {k: placement_range(v) for k, v in sources.items()},
        "panels": panels,
        "probes": len(plan["probe_layouts"]),
        "primary": info["contrasts"],
        "methods": info["methods"],
        "cost": info["usage"],
        "ancestry": summary(detail),
    }


def archive(data, folder):
    programs = rows(folder / "programs.csv") if (folder / "programs.csv").exists() else []
    for row in programs:
        job = data["groups"][int(row["rep"]) - 1][row["arm"]]
        slot = job["slots"][int(row["slot"]) - 1]
        if job["key"] != row["job"] or slot["policy"] != row["full"] or "probe" in slot:
            raise ValueError("Mismatched archive")
        slot["probe"] = {
            k: integer(row[k])
            for k in (
                "full_native",
                "hidden_native",
                "changed",
                "net",
                "full_only",
                "hidden_only",
                "hidden_fault",
                "full_lost",
                "hidden_lost",
            )
        }
        slot["probe"]["status"] = row["status"]
    for group in data["groups"]:
        for arm in protocol.METHODS:
            for slot in group[arm]["slots"]:
                if (slot["status"] == "evaluated") != ("probe" in slot):
                    raise ValueError("Changed archive coverage")
    data["archive"] = summary(folder)["methods"]


def choices(data, records, scores):
    seen = set()
    for row in records:
        rep, arm = row["rep"], row["arm"]
        if (rep, arm) in seen or arm not in ("phase", "wrist"):
            raise ValueError("Unexpected founder rule arm")
        seen.add((rep, arm))
        job = data["groups"][rep - 1][arm]
        job["gate"] = {
            "arrivals": row["edit_arrivals"],
            "choice": row["choice"],
            "mismatch": row["mismatch"],
        }
    if len(seen) != 2 * len(data["groups"]):
        raise ValueError("Incomplete continuation checks")
    data["allocation"] = {arm: scores[arm]["primary"] for arm in ("phase", "wrist")}


def motion_notes(here):
    """Keep proposed observations outside the historical request and program text."""
    proposals = rows(here / "opportunity/results/requests.csv")
    continuous = rows(here / "trajectory/results/requests.csv")
    notes = {}
    for original, changed in zip(proposals, continuous, strict=True):
        if any(original[k] != changed[k] for k in ("job", "arm", "slot", "anchor", "first")):
            raise ValueError("Mismatched placement observations")
        key = original["job"] + "/" + original["slot"]
        if key in notes or original["editable"] != changed["tool"]:
            raise ValueError("Inconsistent original warnings")
        notes[key] = {
            "tool": int(original["editable"]),
            "updated": int(changed["updated"]),
            "note": original["message"],
            "extra": int(original["extra"]),
        }
    return notes


def build(here=protocol.HERE, root=protocol.ROOT):
    check.check(here)
    plan = logs.read(here / "registration.json")["plan"]
    data = base(plan, root, here / "results", here / "detail" / "results")
    archive(data, here / "archive" / "results")
    folder = here / "allocation"
    choices(data, logs.read(folder / "choices.json")["choices"], summary(folder / "results"))
    data["films"] = movies.portable(here / "videos")
    data["gaps"] = geometry.video_series(data["films"]["clips"], here / "geometry")
    data["replication"] = summary(here / "replication" / "results")
    data["camera"] = summary(here / "probe" / "results")["methods"]
    data["pooling"] = summary(here / "pooling" / "results")
    data["screening"] = summary(here / "screening" / "results")
    transfer = here / "deployment" / "results"
    data["deployment"] = summary(transfer)["budgets"]
    data["risk"] = summary(here / "planning")["choices"]
    data["motionNotes"] = motion_notes(here)
    data["tipNotes"] = tip_note.proposals(here)
    data["omissions"] = [
        {
            "searches": int(r["searches"]),
            "arm": r["arm"],
            "omitted": r["omitted"],
            **{k: float(r[k]) for k in ("rate", "reference", "effect_pp")},
        }
        for r in rows(transfer / "omissions.csv")
    ]
    for row in rows(here / "probe" / "results" / "programs.csv"):
        job = data["groups"][int(row["rep"]) - 1][row["arm"]]
        if job["slot"] != integer(row["slot"]):
            raise ValueError("Different selection for removal check")
        if job["slot"]:
            slot = job["slots"][job["slot"] - 1]
            if (
                row["full"] != slot["policy"]
                or integer(row["net"]) != slot["probe"]["net"]
                or bool(row[probe.MASK]) != (slot["probe"]["status"] == "probe")
            ):
                raise ValueError("Inconsistent selected removal evidence")
    return data


def page(data):
    return standalone.page(TEMPLATE.read_text(), data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=protocol.HERE / "index.html")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    html = page(data)
    if args.check:
        if args.out.read_text() != html:
            raise ValueError("Stale pilot comparison")
    else:
        with args.out.open("x") as stream:
            stream.write(html)
    print(len(data["groups"]), "matched searches per arm and", len(data["sources"]), "sources")


if __name__ == "__main__":
    main()
