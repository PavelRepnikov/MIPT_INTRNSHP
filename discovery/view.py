"""Build the offline discovery notebook. No generated Python runs in the browser."""

import argparse
import csv
import difflib
import json
from pathlib import Path

from search import logs

from . import check, lineage, movies, program, progress, prompts, results, settling, telemetry
from . import design as d

HERE = d.HERE
OUTPUT = HERE / "index.html"


def edits(before, after):
    a = before.splitlines()
    b = after.splitlines()
    diff = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [
        i + 1
        for tag, _, _, start, end in diff.get_opcodes()
        if tag in ("replace", "insert")
        for i in range(start, end)
    ]


def diagnostics(record, trials):
    """Keep evaluator-only fields outside the model's training observations."""
    events = {}
    for r in results.failures(trials):
        if r["arm"] in d.ARMS:
            events.setdefault(r["task"], {}).setdefault(r["ever"], {})[r["arm"]] = r["count"]
    comparisons = progress.analyze(results.programs(record), trials)
    tied = {
        r["version"]: {
            name: r[name]
            for name in (
                "leader",
                "train_lifted_gains",
                "train_lifted_losses",
                "validation_lifted_gains",
                "validation_lifted_losses",
            )
        }
        for r in comparisons
        if r["focus"]
    }
    steps = {}
    tags = {}
    runtime = {}
    for r in trials:
        if r["stage"] not in ("prefix", "fork"):
            continue
        key = r["version"]
        row = steps.setdefault(key, {})
        d.check(r["index"] not in row, "one assignment per version and scene")
        flags = {s.split("=")[0]: int(s.split("=")[1]) for s in r["milestones"].split()}
        row[r["index"]] = dict(sorted(flags.items(), key=lambda p: p[1]))
        if r.get("trace_counts"):
            tags.setdefault(key, {})[r["index"]] = json.loads(r["trace_counts"])
        if r.get("policy_seconds") not in ("", None):
            runtime.setdefault(key, {})[r["index"]] = {
                "seconds": float(r["policy_seconds"]),
                "worker": r.get("worker_error") or "",
            }
    return {"events": events, "tied": tied, "steps": steps, "runtime": runtime, "tags": tags}


def collect():
    check.verify()
    record = logs.read(results.DATA / "journal.json")
    rows = {n: r for k in d.TASKS for n, r in results.all_rows(record, k).items()}
    test = record["decisions"]["test"]
    scores, effects = results.summarize(test)
    probes = logs.read(HERE / "readings.json")["cases"]
    checks = {r["id"]: r for cases in probes.values() for r in cases}
    for rec in rows.values():
        leader = rec["leader"]
        if leader:
            rec["changed"] = edits(rows[leader.split(".")[0]]["text"], rec["text"])
        rec["status"] = prompts.outcomes(rec)
        if rec["versions"] and rec["code"].get("probe"):
            rec["tag_sites"] = telemetry.sites(rec["text"])
        for v in rec["versions"]:
            held = record["decisions"]["validation"][rec["task"]]["outcomes"][v["name"]]
            v["validation"] = check.score(held, 16)
            v["camera"] = checks.get(v["name"])

    def clips(folder):
        output = {}
        for k in d.TASKS:
            items = logs.read(folder / f"{k}.json")["clips"]
            for item in items:
                d.check(
                    item["file"].startswith(k + "-")
                    and Path(item["file"]).name == item["file"]
                    and item["file"].endswith(".mp4"),
                    "local movie",
                )
            output[k] = items
        return output

    with (results.DATA / "trials.csv").open(newline="", encoding="utf-8") as file:
        posthoc = diagnostics(record, list(csv.DictReader(file)))
    free = logs.read(settling.OUT)
    d.check(free["test"] == record["receipt"], "post-test D2 data")
    with settling.CSV.open(newline="", encoding="utf-8") as file:
        physics = {"summary": free["summary"], "trials": list(csv.DictReader(file))}
    return {
        "posthoc": posthoc,
        "settling": physics,
        "rows": rows,
        "scores": scores,
        "effects": effects,
        "learning": results.learning(record),
        "requests": {
            name: entry["request"]["body"]["messages"] for name, entry in record["calls"].items()
        },
        "reuse": {r["id"]: r for r in lineage.reuse(record)},
        "reference": logs.read(HERE / "reference.json"),
        "clips": clips(movies.OUT),
        "revisions": clips(movies.OUT / "revisions"),
        "prefix": program.HEADER,
    }


def render(data):
    """Use only the trusted static assets as markup. JSON is inert text."""
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    text = (HERE / "viewer.html").read_text()
    for name, file in (("__STYLE__", "viewer.css"), ("__SCRIPT__", "viewer.js")):
        d.check(text.count(name) == 1, "viewer resource")
        text = text.replace(name, (HERE / file).read_text())
    d.check(text.count("__DATA__") == 1, "data placeholder")
    return text.replace("__DATA__", payload).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    content = render(collect())
    if not args.verify:
        with args.out.open("xb") as file:
            file.write(content)
    d.check(args.out.read_bytes() == content, "offline reader")
    print(args.out, len(content))


if __name__ == "__main__":
    main()
