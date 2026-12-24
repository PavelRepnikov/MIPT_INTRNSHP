"""Audit the pilot's repair chains and test a source-aware error hint on recorded prompts."""

import argparse
import hashlib
import json
import tempfile
from itertools import groupby
from pathlib import Path

from evaluator.protocol import EXCEPTIONS
from report import diagnostics, repair_chains
from search import engine, logs, program

from . import check, protocol
from .check import require

HERE = check.HERE / "retries"


def statement(source, line):
    """Use Python line numbering, including blank lines. Never evaluate generated text."""
    lines = source.split("\n")
    return lines[line - 1].strip() if 1 <= line <= len(lines) else None


def hint(failed_source, fault, slot, anchor):
    """Only public fault codes and a bounded line of already submitted code can enter."""
    line = fault["line"]
    exception = fault["exception"]
    require(type(line) is int and line > 0 and exception in EXCEPTIONS, "public fault")
    require(type(anchor) is int and type(slot) is int and 0 < anchor <= slot, "retry origin")
    text = statement(failed_source, line)
    require(bool(text), "source line")
    evidence = {"slot": slot, "exception": exception, "line": line, "code": text[:180]}
    return (
        "The following data describe the last failed program. Its line numbers refer only "
        f"to slot {slot}. Keep slot {anchor} as the reference for editing. "
        + json.dumps(evidence, ensure_ascii=True)
    )


def prototype(body, message):
    """Add the observation before the last instruction in a copy. Do not send it."""
    system, user = body["messages"]
    prefix, sep, instruction = user["content"].rpartition("\n\n")
    require(
        system["role"] == "system" and user["role"] == "user" and prefix and instruction,
        "edit request",
    )
    return {
        **body,
        "messages": [dict(system), {**user, "content": sep.join((prefix, message, instruction))}],
    }


def records(root):
    slots = check.read(root / "results" / "slots.csv")
    lineage = check.read(root / "detail" / "results" / "lineage.csv")
    for a, b in zip(slots, lineage, strict=True):
        require(all(a[k] == b[k] for k in ("job", "slot", "request", "anchor")), "proposal join")
        yield {
            **a,
            **{k: b[k] for k in ("parent", "request_bytes", "decision", "reply")},
            "method": a["arm"],
            "successes": a["wins"],
            "output_tokens": a["output"],
        }


def traces(root):
    paths = {
        row["job"]: (set(row["path"].split()), int(row["wins"]))
        for row in check.read(root / "detail" / "results" / "paths.csv")
    }
    proposals, attempts = [], []
    for job, group in groupby(records(root), key=lambda r: r["job"]):
        items = list(group)
        path, wins = paths.pop(job)
        require(len(items) == 10, "ten slots")
        proposals.extend(items)
        for t in repair_chains.trace(items):
            kept = str(t["slot"]) in path
            attempts.append(
                {
                    **t,
                    "rep": items[0]["rep"],
                    "on_selected_path": int(kept),
                    "on_successful_selection": int(kept and wins > 0),
                }
            )
    require(not paths and len(proposals) == 1200, "complete repair history")
    return proposals, attempts


def completions(rows, maximum):
    """Identify cap hits in portable data. Export checks the provider finish reasons."""
    for origin in ("live", "shared"):
        for operation in ("initialize", "mutate", "repair"):
            group = [r for r in rows if r["origin"] == origin and r["operation"] == operation]
            clipped = [r for r in group if int(r["output"]) == maximum]
            require(all(r["status"] == "invalid" for r in clipped), "cap classification")
            yield {
                "origin": origin,
                "operation": operation,
                "slots": len(group),
                "output_tokens": sum(int(r["output"]) for r in group),
                "at_cap": len(clipped),
                "tokens_at_cap": len(clipped) * maximum,
            }


def failures(rows, search, registration):
    lookup = {(r["job"], int(r["slot"])): r for r in rows}

    def source(job, i):
        raw = (logs.folder(search / job, i) / "program.py").read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        require(lookup[job, i]["policy"] == "candidate:" + digest, "failure program")
        return program.definitions(raw).decode()

    for (job, i), row in lookup.items():
        folder = logs.folder(search / job, i)
        answer = logs.read(folder / "response.json")
        g = answer["generation"]
        require(
            answer["request"] == row["request"]
            and logs.digest(g) == row["reply"]
            and g["output_tokens"] == int(row["output"])
            and g["finish_reason"]
            == ("length" if g["output_tokens"] == registration["max_tokens"] else "stop"),
            "finish reason",
        )
        if row["operation"] != "repair" or lookup[job, i - 1]["status"] != "failed":
            continue
        last = i - 1
        decision = logs.read(logs.folder(search / job, last) / "decision.json")
        require(
            logs.digest(engine.decision(decision)) == lookup[job, last]["decision"],
            "failure decision",
        )
        request = logs.read(folder / "request.json")
        require(
            logs.digest(request) == row["request"] and request["parent"] == last, "retry request"
        )
        anchor = int(row["anchor"])
        require(request["edit"]["anchor"] == anchor, "repair reference")
        fault = decision["trials"][0]["feedback"]["fault"]
        failed, parent = source(job, last), source(job, anchor)
        body = request["body"]
        shown = body["messages"][-1]["content"]
        require(
            program.functions(parent) in shown
            and (str(fault) in shown or json.dumps(fault, separators=(",", ":")) in shown),
            "stored prompt and failure location",
        )
        message = hint(failed, fault, last, anchor)
        after = prototype(body, message)
        size = len(json.dumps(after).encode())
        require(len(json.dumps(body).encode()) == int(row["request_bytes"]), "original bytes")
        line = fault["line"]
        expr = statement(failed, line)
        yield {
            "job": job,
            "rep": row["rep"],
            "slot": i,
            "origin": row["origin"],
            "anchor": anchor,
            "failed_slot": last,
            "exception": fault["exception"],
            "line": line,
            "matching_trials": sum(t["feedback"].get("fault") == fault for t in decision["trials"]),
            "same_line": int(expr == statement(parent, line)),
            "in_request": int(expr in shown),
            "original_bytes": row["request_bytes"],
            "prototype_bytes": size,
            "fits": int(size <= registration["max_body_bytes"]),
            "prototype": message,
        }


def tabulate(root, folder):
    registration, _ = check.load(root / "registration.json")
    rows, attempts = traces(root)
    folder.mkdir(parents=True)
    diagnostics._csv(folder / "attempts.csv", attempts)
    diagnostics._csv(folder / "depths.csv", list(repair_chains.summarize(attempts)))
    diagnostics._csv(folder / "usage.csv", list(completions(rows, registration["max_tokens"])))
    return rows, registration


def portable(root, sources):
    """Use hashes checked by the viewer audit. Full audit also checks the actual prompts."""
    directory = root / "retries" / "results"
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "tables"
        rows, spec = tabulate(root, folder)
        for file in folder.iterdir():
            require(file.read_bytes() == (directory / file.name).read_bytes(), file.name)
    lookup = {(r["job"], int(r["slot"])): r for r in rows}
    jobs = [
        (job, i)
        for (job, i), r in lookup.items()
        if r["operation"] == "repair" and lookup[job, i - 1]["status"] == "failed"
    ]
    faults = check.read(directory / "faults.csv")
    for (job, i), event in zip(jobs, faults, strict=True):
        row = lookup[job, i]
        anchor = int(row["anchor"])
        require(
            all(event[k] == row[k] for k in ("job", "rep", "slot", "origin", "anchor"))
            and int(event["failed_slot"]) == i - 1
            and event["original_bytes"] == row["request_bytes"],
            "retry linkage",
        )
        line = int(event["line"])
        failed = sources[lookup[job, i - 1]["policy"]]
        parent = sources[lookup[job, anchor]["policy"]]
        fault = {"exception": event["exception"], "line": line}
        text = hint(failed, fault, i - 1, anchor)
        size = int(row["request_bytes"]) + len(json.dumps(text + "\n\n").encode()) - 2
        require(
            event["prototype"] == text
            and int(event["same_line"]) == (statement(failed, line) == statement(parent, line))
            and int(event["prototype_bytes"]) == size
            and int(event["fits"]) == (size <= spec["max_body_bytes"]),
            "retry prototype",
        )
    return {"failure_hints": len(faults)}


def export(out):
    rows, registration = tabulate(check.HERE, out)
    faults = list(failures(rows, protocol.ROOT / "search", registration))
    diagnostics._csv(out / "faults.csv", faults)
    print(len(rows), "recorded replies including reuse,", len(faults), "retries of failed programs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write tables to an unused directory")
    args = parser.parse_args()
    if args.out:
        export(args.out)
    else:
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "audit"
            export(folder)
            same_directory(HERE / "results", folder)


if __name__ == "__main__":
    main()
