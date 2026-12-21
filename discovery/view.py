"""Build the offline discovery notebook. No generated Python runs in the browser."""

import argparse
import csv
import difflib
import json
from pathlib import Path

from search import logs

from . import (
    check,
    estimates,
    feedback,
    lab,
    lineage,
    movies,
    program,
    progress,
    prompts,
    remeasure,
    repeats,
    results,
    runtime,
    settling,
    telemetry,
    visibility,
)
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
        if r["arm"] in ("prefix", *d.ARMS):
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
    timings = {}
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
            timings.setdefault(key, {})[r["index"]] = {
                "seconds": float(r["policy_seconds"]),
                "worker": r.get("worker_error") or "",
            }
    return {"events": events, "tied": tied, "steps": steps, "runtime": timings, "tags": tags}


def previews():
    """Generate the offline planner from actual CLI budgets, without a provider or simulator."""
    examples = {
        "reuse": lab.Experiment(
            ("peg", "kits"),
            seed=811,
            mode="compare-reuse",
            archive="pilot-wins",
            common=2,
            rounds=5,
            train=6,
            validation=16,
            test=96,
        ),
        "peers": lab.Experiment(
            ("peg", "hang"),
            seed=833,
            mode="paired",
            archive="pilot-wins",
            common=2,
            rounds=5,
            train=6,
            validation=16,
            test=96,
        ),
        "signals": lab.Experiment(
            ("peg", "assembly"),
            seed=822,
            mode="transfer",
            feedback="compare-signals",
            common=2,
            rounds=5,
            train=6,
            validation=16,
            test=96,
        ),
        "fields": lab.Experiment(
            ("peg", "kits"),
            seed=844,
            mode="transfer",
            feedback="compare-fields",
            common=2,
            rounds=5,
            train=6,
            validation=16,
            test=96,
        ),
        "library": lab.Experiment(
            ("peg", "hang"),
            seed=855,
            mode="compare-library",
            archive="pilot-wins",
            common=2,
            rounds=5,
            train=6,
            validation=16,
            test=96,
        ),
    }
    options = {}
    for label, study in examples.items():
        single = lab.describe(study)
        settings = single["spec"]
        rows = []
        for n in range(1, d.REQUESTS // study.calls + 1):
            budget = repeats.plan(single, n)
            args = ["--tasks", *settings["tasks"]]
            for k, v in settings.items():
                if k != "tasks":
                    args += ["--" + k, str(v)]
            args += ["--repeats", str(n)]
            rows.append(
                {
                    "tasks": settings["tasks"],
                    "command": "uv run --locked --offline python -m discovery.lab plan "
                    + " ".join(args),
                    "requests": budget["request_cap"],
                    "replays": budget["max_diagnostic_replays"],
                    **budget["max_rollouts"],
                }
            )
        options[label] = rows
    return options


def replay_checks(receipt):
    """Keep the saved-action and fresh sensor-to-action panels distinct."""
    physical, report, rows = check.check_replays()
    d.check(physical["test"] == report["test"] == receipt, "replay evidence")
    recorded = physical["groups"].values()
    return {
        "tasks": check.by_task(physical, rows),
        "recorded": {
            k: sum(r[k] for r in recorded)
            for k in ("records", "actions", "states", "fault_prefixes")
        },
        "programs": report["all"],
        "wins": report["wins"],
        "primary": report["primary"],
        "changes": [r for r in rows if r["match"] == "False"],
    }


def collect():
    check.verify()
    record = logs.read(results.DATA / "journal.json")
    sent = feedback.deliveries(record)
    d.check(results.tabular(sent) == feedback.OUTPUT.read_bytes(), "prompt deliveries")
    destinations = {}
    for row in sent:
        details = set((row["own_details"] + " " + row["peer_details"]).split())
        receivers = (row["peer"] + " " + row["own"]).split()
        destinations.setdefault(row["version"], []).append(
            {name: name in details for name in receivers}
        )
    rows = {n: r for k in d.TASKS for n, r in results.all_rows(record, k).items()}
    test = record["decisions"]["test"]
    scores, effects = results.summarize(test)
    probes = logs.read(HERE / "readings.json")["cases"]
    checks = {r["id"]: r for cases in probes.values() for r in cases}
    measured = logs.read(visibility.OUT)
    d.check(measured["test"] == record["receipt"], "post-test measurement records")
    repeated = {r["id"]: r for cases in measured["cases"].values() for r in cases}
    d.check(
        repeated.keys() == checks.keys()
        and measured["summary"] == visibility.summary(list(repeated.values())),
        "signal sample",
    )
    for rec in rows.values():
        # The pilot shortens claims to 360 characters for feedback. The reader can
        # show the complete lines since it is separate from the model's context.
        original = {k.lower(): v.strip() for k, v in program.NOTE.findall(rec["text"])}
        d.check({k: v[:360] for k, v in original.items()} == rec["claims"], "source comments")
        rec["comments"] = original
        leader = rec["leader"]
        if leader:
            rec["changed"] = edits(rows[leader.split(".")[0]]["text"], rec["text"])
        rec["status"] = prompts.outcomes(rec)
        if rec["versions"] and rec["code"].get("probe"):
            rec["tag_sites"] = telemetry.sites(rec["text"])
        for v in rec["versions"]:
            held = record["decisions"]["validation"][rec["task"]]["outcomes"][v["name"]]
            v["validation"] = check.score(held, 16)
            v["camera"] = checks[v["name"]]
            v["audit"] = repeated[v["name"]]
            d.check(v["camera"]["record"] == v["audit"]["record"], "same camera and signal example")

    def clips(folder, tasks=d.TASKS):
        output = {}
        for k in tasks:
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
    clock = logs.read(runtime.SAMPLES)
    d.check(clock["test"] == record["receipt"], "post-test ToolHang data")
    resets = logs.read(estimates.OUT)
    repeat = logs.read(remeasure.OUT / "kits.json")
    d.check(resets["test"] == repeat["test"] == record["receipt"], "public estimates")
    with settling.CSV.open(newline="", encoding="utf-8") as file:
        physics = {"summary": free["summary"], "trials": list(csv.DictReader(file))}
    return {
        "posthoc": posthoc,
        "replay_checks": replay_checks(record["receipt"]),
        "plans": previews(),
        "signal_stats": measured["summary"],
        "destinations": destinations,
        "delivery_stats": feedback.summary(sent),
        "winning_stats": feedback.summary([r for r in sent if r["outcome"] == "success"]),
        "settling": physics,
        "estimates": resets["groups"],
        "remeasure": repeat["summary"],
        "delayed": clips(remeasure.OUT, ("kits",)),
        "cpu": [
            {
                "version": row["id"],
                "original": row["steps"],
                "matched": row["matched"],
                "cpu": row["ticks"][-1] / row["ticks_per_s"],
                "status": row["status"],
            }
            for row in clock["cases"]
        ],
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
        "retries": clips(movies.OUT / "retries", ("kits",)),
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
