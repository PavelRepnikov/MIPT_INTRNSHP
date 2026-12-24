"""Build the offline viewer from published trials, prompts and verified paired videos."""

import argparse
import html
import json
import lzma
import re
from collections import defaultdict
from pathlib import Path

from discovery.design import STAGES, check
from search import logs

from . import (
    archive_review,
    conditions,
    evidence,
    films,
    messages,
    origin,
    plan,
    progress,
    publish,
    replay,
    runtime,
    sensitivity,
    study,
)
from . import check as independent

HERE = plan.HERE
OUTPUT = HERE / "index.html"


def number(value):
    return int(value) if value != "" else None


def evidence_block(request, previous):
    """Distinguish delivered text from the alternative rendering of that very same history."""
    ctx = request.get("context")
    if not ctx:
        return None
    arm = request["slot"].split("-")[1]
    notes = messages.blocks(previous)
    check(ctx["blocks"] == {k: logs.digest(v) for k, v in notes.items()}, "both record digests")
    text = request["body"]["messages"][-1]["content"]
    check(
        text.endswith(messages.OPEN + notes[arm] + messages.END + messages.FOOTER),
        "the displayed message was sent",
    )
    return {"arm": arm, "previous": ctx["previous"], "tokens": ctx["tokens"], "text": notes}


def key(i, version):
    return f"{i}/{version.split('.')[0]}"


def fields(t, metric=None):
    """Only store the needed signal, milestones and error, never a second raw journal."""
    return {
        "r": t["outcome"],
        "steps": int(t["steps"]),
        "issue": t["exception"] or t["worker_error"],
        "line": number(t["source_line"]),
        "events": t["milestones"],
        "value": number(t[metric]) if metric else None,
        "change": t["v1_difference"],
        "start": number(t["v1_step"]),
        "close": number(t["close_step"]),
    }


def content(out, index, changes=(), second=()):
    raw = logs.read(out / "journal.json")["files"]
    summary = logs.read(out / "summary.json")
    check(summary["test"] == index["test"], "same held-out data")
    programs = {}
    previous_system = None
    for i in evidence.REPEATS:
        base = f"search/repeat-{i:02d}"
        for task in plan.SPEC.tasks:
            seals = {s: raw[f"{base}/{s}/{task}/seal.json"]["data"] for s in STAGES}
            entries = {**seals["prefix"]["rows"], **seals["fork"]["rows"]}
            for name, entry in entries.items():
                req = raw[f"{base}/requests/{name}/request.json"]
                system, user = req["body"]["messages"]
                check(
                    previous_system is None or previous_system == system["content"],
                    "shared instructions",
                )
                previous_system = system["content"]
                history = [
                    entries[k] for k in independent.history(task, entry["arm"], entry["turn"])
                ]
                records = evidence_block(req, history)
                programs[key(i, name)] = {
                    **{
                        k: entry.get(k)
                        for k in (
                            "name",
                            "arm",
                            "turn",
                            "task",
                            "claims",
                            "text",
                            "problem",
                            "audit",
                            "leader",
                            "shown",
                            "usage",
                            "first_move_diff",
                        )
                    },
                    "repeat": i,
                    "prompt": user["content"],
                    "record": records,
                    "versions": [
                        {"name": v["name"], "policy": v["policy"], "train": [], "validation": []}
                        for v in entry["versions"]
                    ],
                    "forecast": {},
                    "rerun": {},
                }
    for f in independent.table(out / "forecasts.csv"):
        prog = programs[key(f["repeat"], f["id"])]
        prog["forecast"][f["panel"]] = f
    for f in second:
        prog = programs[key(f["repeat"], f["id"])]
        prog["rerun"][f["panel"]] = {
            "verdict": f["verdict"],
            "eligible": f["eligible"],
            "delta": f["delta"],
            "values": json.loads(f["values"]),
        }
    diffs = {x["record"]: x for x in changes if x["match"] != "True"}
    test = defaultdict(list)
    for t in independent.table(out / "trials.csv"):
        if t["stage"] == "test":
            label = "/".join(t[k] for k in ("repeat", "task", "arm"))
            check(len(test[label]) == int(t["index"]), "ordered scene list")
            test[label].append(
                {**fields(t), "seed": int(t["seed"]), "changed": diffs.get(t["record"])}
            )
            continue
        prog = programs[key(t["repeat"], t["version"])]
        part = "validation" if t["stage"] == "validation" else "train"
        version = prog["versions"][int(t["version"][-1])]
        check(
            len(version[part]) == int(t["index"]) and t["version"] == version["name"], "panel order"
        )
        item = fields(t, prog["forecast"][part]["metric"])
        item["changed"] = diffs.get(t["record"])
        version[part].append(item)
    return {
        "summary": summary,
        "programs": programs,
        "test": test,
        "system": previous_system,
        "schedule": index["groups"],
        "videos": {m["record"]: m for m in index["movies"]},
        **{
            k: independent.table(out / (k + ".csv"))
            for k in ("pairs", "learning", "calls", "responses", "milestones")
        },
    }


def diagnostics(out):
    return {
        "summary": logs.read(out / "summary.json"),
        "accuracy": independent.table(out / "accuracy.csv"),
        "choices": independent.table(out / "choices.csv"),
        "effects": independent.table(out / "effects.csv"),
        "citations": independent.table(out / "mentions.csv"),
        "cards": origin.cards(logs.read(plan.SOURCE)["repeats"][0]["views"]["text"]["report"]),
    }


def cpu_details(sample, verification):
    return {
        "attempts": sample["attempts"],
        "lost": sample["lost"],
        "limit": sample["cpu_limit"],
        "timing": verification["timing"],
        "rows": [
            {
                **{
                    k: row[k]
                    for k in ("repeat", "version", "index", "group", "steps", "matched", "status")
                },
                "cpu": row["ticks"][-1] / row["ticks_per_s"],
            }
            for row in verification["cases"]
        ],
    }


def archived():
    """Distinct from the pre-validation decisions for the current search."""
    folder = archive_review.OUT
    archive_review.publish.verify(archive_review.outputs(), folder)
    return {
        "summary": logs.read(folder / "summary.json")["choices"],
        "accuracy": independent.table(folder / "accuracy.csv"),
        "choices": independent.table(folder / "choices.csv"),
    }


def add_conditions(data, folder):
    """Attach the summary for each assignment. Only movies need measurements on every step."""
    summary = logs.read(folder / "summary.json")
    data["conditions"] = {
        "counts": independent.conditions(directory=folder),
        "timing": summary["timing"],
        "steps": summary["steps"],
    }
    cases = independent.table(folder / "episodes.csv")
    wanted = {c["record"] for g in data["schedule"] for c in g["clips"] if c["stage"] == "test"}
    with lzma.open(folder / "margins.jsonl.xz", "rb") as raw:
        for t, line in zip(cases, raw, strict=True):
            group = "/".join(t[k] for k in ("repeat", "task", "arm"))
            item = data["test"][group][int(t["index"])]
            check(
                int(t["seed"]) == item["seed"] and t["outcome"] == item["r"], "native scene summary"
            )
            item["checkpoint"] = number(t["checkpoint"])
            for scope, field in (("all", "isolated"), ("after", "after")):
                item[field] = {
                    name: [
                        int(t[scope + "_only_" + name]),
                        float(t[scope + "_" + name + "_mm"])
                        if t.get(scope + "_" + name + "_mm")
                        else None,
                    ]
                    for name in independent.TERMS[t["task"]]
                    if t[scope + "_only_" + name]
                }
            if t["record"] in wanted:
                sample = json.loads(line)
                movie = data["videos"][t["record"]]
                check(
                    sample["record"] == t["record"] and movie["steps"] == len(sample["values"]),
                    "film and margin timeline",
                )
                # The sign of a very small margin determines the verdict. Preserve full precision.
                movie["margins"] = sample["values"]
                wanted.remove(t["record"])
    check(not wanted, "all test movies have measurements")


def collect(root):
    independent.verify()
    raw = logs.read(publish.OUT / "journal.json")
    check(raw == publish.compact(root), "viewer from the recorded search")
    check(logs.read(plan.RECEIPTS / "choices.json") == study.choices(root), "chosen programs")
    groups = films.verify(root)
    results = independent.replays()
    observed = independent.signals()
    independent.timing()
    records = independent.table(replay.OUT / "policy.csv")
    reruns = independent.table(replay.OUT / "forecasts.csv")
    data = content(publish.OUT, groups, records, reruns)
    data["diagnostics"] = diagnostics(progress.OUT)
    data.update(replays=results, settling=independent.table(replay.OUT / "settling.csv"))
    data["archives"] = archived()
    data["single_layout"] = observed["single_layout"]
    data["selection_events"] = observed["selection_events"]
    add_conditions(data, conditions.OUT)
    data["sensitivity"] = sensitivity.verify()
    data["cpu_changes"] = [
        row
        for row in independent.table(HERE / "affinity/cases.csv")
        if row["a_status"] != row["b_status"] or row["a_matched"] != row["b_matched"]
    ]
    data["reelections"] = independent.table(HERE / "affinity/choices.csv")
    check(
        all(
            key(row["repeat"], row[field]) in data["programs"]
            for row in data["reelections"]
            for field in ("original", "repeat_choice")
        ),
        "each selection points at a submitted program",
    )
    data["cpu"] = cpu_details(logs.read(runtime.frozen()), logs.read(runtime.OUT))
    check(
        all(key(row["repeat"], row["version"]) in data["programs"] for row in data["cpu"]["rows"]),
        "every CPU observation links to its source",
    )
    data["durations"] = {
        name: logs.read(replay.OUT / f"{name}.json")["timing"] for name in replay.MODES
    }
    data["movies_elapsed"] = groups["elapsed_s"]
    data["settling_elapsed"] = logs.read(replay.OUT / "settling.json")["elapsed_s"]
    return data


def encode(data):
    return (
        json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )


def media(data):
    links = []
    for movie in data["videos"].values():
        name = movie["name"]
        check(re.fullmatch(r"[a-z0-9.-]+", name) and ".." not in name, "local movie")
        path = "movies/" + name
        links.append(
            f'<li><a href="{path}.mp4">{html.escape(name)}</a> · <a href="{path}.png">кадр</a></li>'
        )
    return "\n".join(links)


def overview(summary):
    counts = summary["arms"]
    difference = summary["primary"]["mean"]["mean_pp"]
    shown = f"{difference:+.2f}".replace(".", ",") if difference else "0,00"

    def count(k):
        return f"<b>{counts[k]['wins']}</b> из {counts[k]['n']}"

    winning = summary["primary"]["mean"]["positive"]
    note = (
        "Ни одна программа не решила задачу целиком. При таких результатах нельзя судить о равноценности методов."
        if not any(counts[a]["wins"] for a in plan.SPEC.arms)
        else f"Проверка дала больше побед в {winning} из 3 повторов."
    )
    return (
        '<div class="big"><span>Разница в доле успехов</span>'
        f"<strong>{shown} <small>п. п.</small></strong></div>"
        f"<div><span>С проверкой</span><strong>{count('audit')}</strong></div>"
        f"<div><span>Сводка</span><strong>{count('record')}</strong></div>"
        f"<p>Обе ветки прошли те же 256 сцен в трёх повторах. {note}</p>"
    )


def render(data):
    doc = (HERE / "viewer.html").read_text()
    for symbol, item in (
        ("__CSS__", (HERE / "viewer.css").read_text()),
        ("__PLAY__", (HERE / "play.js").read_text()),
        ("__JS__", (HERE / "viewer.js").read_text()),
        ("__MEDIA__", media(data)),
        ("__OVERVIEW__", overview(data["summary"])),
        # Last. Text from model code cannot inject markup or substitute template variables.
        ("__DATA__", encode(data)),
    ):
        check(doc.count(symbol) == 1, "one template field " + symbol)
        doc = doc.replace(symbol, item)
    return doc.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    item = render(collect(args.root))
    if args.verify:
        check(item == args.output.read_bytes(), "verified offline report")
    else:
        args.output.write_bytes(item)
    print(args.output, len(item))


if __name__ == "__main__":
    main()
