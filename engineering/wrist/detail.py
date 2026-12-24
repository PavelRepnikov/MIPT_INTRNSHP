"""Audit what separated each pair of histories, and who wrote the selected place()."""

import argparse
import ast
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from evaluator import sandbox
from search import engine, logs, program
from study import design

from . import protocol, runner

PHASES = ("perceive", "grasp", "transport", "place")
HERE = protocol.HERE / "detail"


def syntax(source, row):
    """Check declared phase identities independently, without importing generated code."""
    tree = ast.parse(program.definitions(source))
    parts = {node.name: ast.dump(node) for node in tree.body if isinstance(node, ast.FunctionDef)}
    if len(tree.body) != 4 or set(parts) != set(PHASES):
        raise ValueError("Unexpected set of phases")
    full = "\n".join(parts[name] for name in PHASES)
    if (
        hashlib.sha256(full.encode()).hexdigest() != row["identity"]
        or sandbox.identifier(source) != row["policy"]
    ):
        raise ValueError("Different program identity")
    return {name: hashlib.sha256(parts[name].encode()).hexdigest() for name in PHASES}


def inherit(history, row, phases):
    """Return indices in the anchor chain and the last author of place()."""
    slot = row["slot"]
    if slot != len(history) + 1:
        raise ValueError("Unexpected slot")
    if not phases:
        return [], None
    if "edit" not in row:
        return [slot], slot
    anchor = row["edit"]["anchor"]
    if not 1 <= anchor < slot or not history[anchor - 1]["path"]:
        raise ValueError("Missing immutable anchor")
    parent = history[anchor - 1]
    changed = [p for p in PHASES if phases[p] != parent[p]]
    allowed = row["edit"]["allowed"]
    if changed != row["changed"] or (allowed is not None and changed != [allowed]):
        raise ValueError("Unreported phase change")
    writer = slot if "place" in changed else parent["writer"]
    return [*parent["path"], slot], writer


def history(root, job, slots):
    """Join the chain used for reply sharing with the chain used for code inheritance."""
    rows = []
    for slot in range(1, job.slots + 1):
        folder = logs.folder(root / "search" / job.key, slot)
        decision = logs.read(folder / "decision.json")
        response = logs.read(folder / "response.json")
        item = slots[job.key, slot]
        expected = decision["request_sha256"]
        if item["request"] != expected or response["request"] != expected:
            raise ValueError("Request fingerprint mismatch")
        src = folder / "program.py"
        phases = {}
        if decision.get("policy") and decision["status"] != "duplicate":
            phases = syntax(sandbox.load_source(src), decision)
        path, writer = inherit(rows, decision, phases)
        rows.append(
            {
                "job": job.key,
                "arm": job.condition,
                "rep": job.repetition,
                "slot": slot,
                "request": expected,
                "phase_request": item["phase_request"],
                "added": item["added"] == "True",
                "reply": logs.digest(response["generation"]),
                "decision": logs.digest(engine.decision(decision)),
                "shared_from": decision["shared_from"],
                "model": decision["model"],
                "request_bytes": decision["request_bytes"],
                "generation_s": decision.get("generation_s"),
                "interrupted": decision["status"] == "interrupted",
                "parent": decision["parent"],
                "anchor": decision.get("edit", {}).get("anchor"),
                "path": path,
                "writer": writer,
                **{name: phases.get(name) for name in PHASES},
            }
        )
    return rows


def separate(phase, wrist):
    """Identify the first unequal component of the two running history hashes."""
    for b, w in zip(phase, wrist, strict=True):
        if b["slot"] != w["slot"]:
            raise ValueError("Unmatched slot")
        for field in ("request", "reply", "decision"):
            if b[field] != w[field]:
                if field == "request" and w["added"] and b[field] == w["phase_request"]:
                    return b["slot"], "paragraph"
                return b["slot"], field
    return None, "identical"


def path_row(job, choice, rows, slots):
    selected = choice["slot"]
    path, writer, author = [], None, "empty"
    if selected is not None:
        row = rows[selected - 1]
        path, writer = row["path"], row["writer"]
        if not path or not writer:
            raise ValueError("Selected program has no author")
        source = slots[job.key, writer]
        if choice["policy"] != slots[job.key, selected]["policy"]:
            raise ValueError("Different slot identity")
        if row["place"] != rows[writer - 1]["place"]:
            raise ValueError("The chosen placement function changed")
        if source["operation"] == "initialize":
            author = "initial"
        elif not source["allowed"]:
            author = "rewrite"
        else:
            author = "wrist" if source["added"] == "True" else "phase"
    return {
        "job": job.key,
        "arm": job.condition,
        "rep": job.repetition,
        "slot": selected,
        "path": path,
        "writer": writer,
        "author": author,
        "exposed": any(rows[i - 1]["added"] for i in path),
        "replaced": any(rows[i - 1]["added"] and i != writer for i in path),
        "wins": choice["wins"],
    }


def pairs(histories, selected, slots):
    for rep in sorted(selected):
        b, w = (histories[rep, arm] for arm in ("phase", "wrist"))
        slot, why = separate(b, w)
        for arm in ("phase", "wrist"):
            rows = histories[rep, arm]
            chosen = selected[rep][arm]
            proposal = slots[chosen["job"], slot] if slot else {}
            yield {
                "rep": rep,
                "job": chosen["job"],
                "arm": arm,
                "first": slot,
                "difference": why,
                "during_interruption": any(r["interrupted"] for r in rows[:slot]),
                **{
                    k: proposal.get(k)
                    for k in (
                        "anchor",
                        "operation",
                        "status",
                        "observations",
                        "tracker_calls",
                        "new_tracker",
                        "changed",
                        "gains",
                        "losses",
                        "retained",
                        "selected",
                    )
                },
                "ancestor": slot in chosen["path"],
                "wrote_place": bool(slot and slot == chosen["writer"]),
                "selected_wins": chosen["wins"],
            }


def validation(job, curve):
    for panel in curve:
        for record in panel["trials"]:
            events = record["events"]
            yield {
                "job": job.key,
                "arm": job.condition,
                "rep": job.repetition,
                "checkpoint": panel["checkpoint"],
                "slot": panel["slot"],
                "scene": record["scene"],
                "outcome": record["outcome"],
                "steps": record["steps"],
                "lift": "lifted" in events,
                "entered": "entered" in events,
            }


def describe(data, root, results):
    plan = data["manifest"]["identity"]["plan"]
    with (results / "slots.csv").open(newline="") as stream:
        slots = {(r["job"], int(r["slot"])): r for r in csv.DictReader(stream)}
    if len(slots) != plan["budget"]["proposal_slots"]:
        raise ValueError("Incomplete proposals")
    tables = {"validation": [], "lineage": [], "paths": []}
    histories, selected = {}, {}
    for job in design.jobs(plan):
        rows = history(root, job, slots)
        histories[job.repetition, job.condition] = rows
        pick = path_row(job, data["test"][job.key], rows, slots)
        selected.setdefault(job.repetition, {})[job.condition] = pick
        tables["paths"].append(pick)
        tables["lineage"].extend(rows)
        tables["validation"].extend(validation(job, data["validation"][job.key]["curve"]))
    tables["first"] = list(pairs(histories, selected, slots))
    return tables


def summarize(tables):
    out = {
        "differences": dict(
            Counter(r["difference"] for r in tables["first"] if r["arm"] == "wrist")
        )
    }
    for arm in protocol.METHODS:
        items = [r for r in tables["paths"] if r["arm"] == arm]
        matched = [r for r in tables["first"] if r["arm"] == arm and r["difference"] == "paragraph"]
        counts = {}
        for tag in ("initial", "rewrite", "phase", "wrist", "empty"):
            paths = [r for r in items if r["author"] == tag]
            counts[tag] = {
                "programs": len(paths),
                "any": sum(bool(r["wins"]) for r in paths),
                "wins": sum(r["wins"] for r in paths),
            }
        out[arm] = {
            "authors": counts,
            "exposed_ancestry": sum(r["exposed"] for r in items),
            "superseded": sum(r["replaced"] for r in items),
            "matched": len(matched),
            "signal": sum(int(r["observations"]) > 0 for r in matched),
            "evaluated": sum(r["status"] == "evaluated" for r in matched),
            "new_tracker": sum(r["new_tracker"] == "True" for r in matched),
            "changed": sum(int(r["changed"]) > 0 for r in matched),
            "gain": sum(int(r["gains"]) > int(r["losses"]) for r in matched),
            "loss": sum(int(r["gains"]) < int(r["losses"]) for r in matched),
            "retained": sum(r["retained"] == "True" for r in matched),
            "ancestor": sum(r["ancestor"] for r in matched),
            "writer": sum(r["wrote_place"] for r in matched),
            "selected": sum(r["selected"] == "True" for r in matched),
        }
    return out


def export(data, root, results, out):
    tables = describe(data, root, results)
    summary = summarize(tables)
    out.mkdir(parents=True)
    for name, rows in tables.items():
        with (out / f"{name}.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            for row in rows:
                if "path" in row:
                    row = {**row, "path": " ".join(map(str, row["path"]))}
                writer.writerow(row)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(len(tables["validation"]), "validation assignments and", len(tables["paths"]), "lineages")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--results", type=Path, default=protocol.HERE / "results")
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    data = runner.run("test", demo_root=args.rehearsal, audit=True)
    export(data, args.rehearsal or protocol.ROOT, args.results, args.out)


if __name__ == "__main__":
    main()
