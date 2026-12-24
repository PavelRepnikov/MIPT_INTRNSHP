"""Build the Russian offline reader, including the code, paired outcomes and untrusted claims."""

import argparse
import html
import json
from pathlib import Path

from discovery.design import check
from experiments import records
from search import logs

from . import (
    cache_case,
    closing,
    diagnostics,
    feedback,
    films,
    journal,
    plan,
    probe,
    publish,
    replay,
    runtime,
    settling,
    source,
    ties,
)
from . import check as independent

HERE = plan.HERE
OUTPUT = HERE / "index.html"


def series(rows):
    return [
        [item["outcome"], item["steps"], item["milestones"], item["worker_error"]] for item in rows
    ]


def programs(repeat, decisions, requests, validation, probes):
    result = {}
    for family, entry in decisions.items():
        name = f"{repeat}/{family}"
        call = requests[family]
        record = {
            k: entry.get(k)
            for k in (
                "text",
                "claims",
                "problem",
                "leader",
                "usage",
                "shown",
                "first_move_diff",
                "execution",
                "reuse",
                "signals",
                "fields",
            )
        }
        record["prompt"] = call["body"]["messages"][-1]["content"]
        record["versions"] = [
            {
                "train": v["train"],
                "validation": [x["result"] for x in validation[v["name"]]],
                "policy": v["policy"],
            }
            for v in entry["versions"]
        ]
        if name in probes:
            record["switch"] = probes[name]
        result[name] = record
    return result


def details(raw, films_data):
    files = raw["files"]
    trials = films.rows()
    vr = logs.read(probe.OUT)
    probes = {
        f"{x['job']['repeat']}/{x['job']['program']}": {**probe.interpret(x), "job": x["job"]}
        for x in vr["results"]
    }
    pairs = []
    controllers = {}
    windows = []
    for i in journal.REPEATS:
        base = f"search/repeat-{i:02d}"
        for task in plan.SPEC.tasks:
            seals = {
                s: files[f"{base}/{s}/{task}/seal.json"]["data"]
                for s in ("prefix", "fork", "validation", "test")
            }
            rows = {**seals["prefix"]["rows"], **seals["fork"]["rows"]}
            requests = {n: files[f"{base}/requests/{n}/request.json"] for n in rows}
            controllers.update(
                programs(i, rows, requests, seals["validation"]["validation"], probes)
            )
            panel = [
                t for t in trials if t["task"] == task and t["repeat"] == i and t["stage"] == "test"
            ]
            tests = {arm: series([x for x in panel if x["arm"] == arm]) for arm in plan.SPEC.arms}
            pairs.append(
                {
                    "task": task,
                    "repeat": i,
                    "tests": tests,
                    "choices": seals["test"]["selected"],
                    "counts": files[base + "/summary.json"]["paired"][task],
                }
            )
        block = files["memory.json"]["repeats"][i - 1]
        windows.append(
            {
                "entries": block["views"]["entries"],
                "tokens": block["views"]["tokens"],
                "blocks": block["views"]["text"],
                "draft": {r["id"]: r for r in block["extract"]["lessons"]},
                "review": {r["id"]: r for r in block["review"]["lessons"]},
            }
        )
    movies = {x["record"]: x for x in films_data["movies"]}
    return {
        "summary": logs.read(publish.OUT / "summary.json"),
        "panels": files["search/manifest.json"]["panels"],
        "pairs": pairs,
        "programs": controllers,
        "review": windows,
        "source": source.load(),
        "choices": logs.read(journal.RECEIPTS / "choices.json")["choices"],
        "transfer": independent.table(publish.OUT / "transfer.csv"),
        "curves": independent.table(publish.OUT / "learning.csv"),
        "groups": films_data["groups"],
        "movies": movies,
        "ties": logs.read(ties.FROZEN)["cases"],
        "tie_results": logs.read(ties.OBSERVED),
    }


def collect(root):
    independent.verify()
    raw = logs.read(publish.OUT / "journal.json")
    check(raw == publish.compact(root), "same sources for the viewer")
    check(ties.select(root) == logs.read(ties.FROZEN), "same alternatives")
    check(ties.observe(root, logs.read(ties.FROZEN)) == logs.read(ties.OBSERVED), "same diagnostic")
    data = details(raw, films.verify(root, films.OUT, films.schedule()))
    check(len(data["programs"]) == 54 and len(data["pairs"]) == 6, "viewer coverage")
    data["audit"] = logs.read(diagnostics.OUT)
    check(data["audit"] == diagnostics.readout(root), "same code and first close")
    for row in closing.verify(root):
        name = f"{row['repeat']}/{row['name']}"
        data["programs"][name].setdefault("closing", []).append(row)
    audit = logs.read(feedback.OUT)
    check(audit == feedback.collect(root), "action-only messages for an offline comparison")
    for row in audit["programs"]:
        data["programs"][f"{row['repeat']}/{row['id']}"]["audit"] = row["packet"]
    clock = None
    if runtime.OUT.exists():
        clock = logs.read(runtime.OUT)
        check(clock["test"] == data["summary"]["test"], "same study for worker clocks")
        data["runtime"] = clock["summary"]
    data["cache_case"] = list(cache_case.rows(raw["files"], films.rows(), clock))
    data["checks"] = {}
    if (replay.OUT / "settling.json").exists():
        stable = logs.read(replay.OUT / "settling.json")
        observed, raw = settling.derive(settling.cases(films.rows()), stable["episodes"])
        check(
            observed == {k: v for k, v in stable.items() if k != "elapsed_s"}
            and raw == (replay.OUT / "settling.csv").read_bytes(),
            "same D2 completions",
        )
        data["stability"] = independent.table(replay.OUT / "settling.csv")
    for mode in replay.MODES:
        path = replay.OUT / (mode + ".json")
        if path.exists():
            receipt = logs.read(path)
            check(receipt["test"] == data["summary"]["test"], "verified same pilot")
            data["checks"][mode] = receipt
    if "policy" in data["checks"]:
        policy = data["checks"]["policy"]
        path = replay.OUT / "policy.csv"
        check(records.file_hash(path) == policy["table_sha256"], "same rerun table")
        changes = [r for r in independent.first_changes(independent.table(path)) if r["arms"]]
        check(
            len(changes) == policy["primary"]["records"] - policy["primary"]["matched"],
            "all changed test records",
        )
        data["changed_tests"] = changes
    return data


def assets(data):
    sources = []
    for view in data["movies"].values():
        name = html.escape(view["name"], quote=True)
        sources.append(
            f'<li><a href="movies/{name}.mp4">{name}</a> · <a href="movies/{name}.png">кадр</a></li>'
        )
    return "\n".join(sources)


def encode(data):
    return (
        json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )


def render(data):
    template = (HERE / "viewer.html").read_text()
    contents = {
        "__CSS__": (HERE / "viewer.css").read_text(),
        "__JS__": (HERE / "viewer.js").read_text(),
        "__ASSETS__": assets(data),
        "__PAYLOAD__": encode(data),
    }
    for key, value in contents.items():
        check(template.count(key) == 1, "one " + key)
        template = template.replace(key, value)
    return template.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = render(collect(args.root))
    if not args.verify:
        with args.output.open("xb") as file:
            file.write(raw)
    check(args.output.read_bytes() == raw, "offline report")
    print(args.output, len(raw))


if __name__ == "__main__":
    main()
