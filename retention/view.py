"""Build the offline Russian explorer. Untrusted experimental text is always inert."""

import argparse
import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path

from . import check, exposure, feedback, transfer

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "viewer.html.in"
PAGE = HERE / "index.html"


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        .replace("&", r"\u0026")
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
    )


def trial(t):
    flags = check.TAGS[t["task"]]
    return [
        t["outcome"],
        int(t["steps"]),
        int(t["H"]),
        t["own"],
        *(int(t["step_" + k] or 0) for k in flags),
    ]


def timeline(task, flags, row):
    """Run-length encode simultaneous conditions, with one-based inclusive end steps."""
    names = (
        ("depth", "y", "z")
        if task == "peg"
        else ("insert_xy", "cap_xy", "cap_z", "free_insert", "free_cap")
    )
    spans = []
    for end, bits in enumerate(flags, 1):
        check.require(len(bits) == len(names), "right number of task conditions")
        mask = sum(int(hit) << k for k, hit in enumerate(bits))
        if not spans or spans[-1][1] != mask:
            spans.append([end, mask])
        else:
            spans[-1][0] = end
    single = []
    for k, name in enumerate(names):
        at = row["all_only_" + name]
        if at:
            excess = float(row["all_" + name + "_mm"]) if k < 3 else None
            single.append([k, int(at), excess])
    return [spans, single]


def next_requests(home=HERE):
    """Keep actual cards and unsent sample blocks separate from the scored study."""
    inputs = exposure.inputs(home)
    audit = feedback.derive(home / "results")
    totals = exposure.derive(inputs, audit)["exposure_groups"]
    cases = []
    for r in audit["feedback"]:
        cases.append(
            {
                k: r[k]
                for k in ("unit", "turn", "slot", "source", "first", "second", "index", "group")
            }
        )
    return {
        "inputs": {f"{u}/{turn}": msg for (u, turn), msg in inputs.items()},
        "comparisons": cases,
        "totals": totals,
    }


def collect(home=HERE):
    summary = check.verify(home)
    results = home / "results"
    files = check.read(results / "journal.json")["files"]
    design = files["manifest.json"]["design"]
    data = check.read(results / "summary.json")
    check.require(all(data[k] == v for k, v in summary.items()), "same headline")
    units = {}
    cards = {r["case"]: r["cards"]["hold"] for r in check.read(home / "archive.json")["cases"]}
    common = None
    calls = {(r["unit"], r["name"]): r for r in check.table(results / "calls.csv")}
    descent = {(r["unit"], r["name"]): r for r in check.table(results / "descent.csv")}
    for path in sorted(design["units"]):
        unit = design["units"][path]
        rows = check.stamp(files, path, unit, "fork")["data"]["rows"]
        donor = cards[unit["donor"]]
        prompts = {}
        proposals = {}
        for name, row in sorted(rows.items()):
            entry = {
                "arm": row["arm"],
                "turn": row["turn"],
                "text": row["text"],
                "notes": row["claims"],
                "problem": row["problem"],
                "versions": [v["name"] for v in row["versions"]],
            }
            if row["arm"] == "anchor":
                entry["archive"] = row["archive"]
                entry["prior"] = row["prior"]
            else:
                call = calls[path, name]
                key = path + "/requests/" + name
                request = files[key + "/request.json"]
                body = request["body"]
                system, message = [x["content"] for x in body["messages"]]
                if common is None:
                    common = system
                check.require(system == common, "same instructions")
                stem, ending = message.rsplit("\n\nRecommended parent\n", 1)
                check.require(
                    ending == row["parent"] and prompts.setdefault(row["turn"], stem) == stem,
                    "common context",
                )
                entry.update(
                    parent=row["parent"],
                    reports=row["reports"],
                    call=call,
                    descent=descent[path, name],
                    excerpts=transfer.locate(request, rows, donor, row, descent[path, name]),
                )
            proposals[name] = entry
        units[path] = {
            "case": unit["case"],
            "repeat": unit["repeat"],
            "task": unit["task"],
            "choices": files["choices.json"]["choices"][path],
            "programs": proposals,
            "donor": {"version": donor["id"], "text": donor["text"], "case": unit["donor"]},
            "seeds": unit["panels"],
            "panels": {p: {} for p in check.PHASES},
            "prompts": prompts,
            "pairs": unit["pairs"],
        }
    # These traces were collected after the outcome was frozen, and only on
    # layouts where the archived Recent controller failed in case two.
    camera = {t["record"]: t for t in check.table(home / "faults/episodes.csv")}
    check.require(len(camera) == 75, "all test camera comparisons")
    for t in check.table(results / "trials.csv"):
        panel = units[t["unit"]]["panels"][t["stage"]].setdefault(t["version"], [])
        check.require(len(panel) + 1 == int(t["index"]), "ordered scene data")
        panel.append(trial(t))
        if t["stage"] == "test" and int(t["H"]):
            units[t["unit"]].setdefault("firstH", {})[t["version"] + "/" + t["index"]] = int(
                t["hold"]
            )
        if raw := camera.pop(t["record"], None):
            check.require(
                t["stage"] == "test"
                and t["case"] == "2"
                and all(raw[k] == t[k] for k in ("seed", "unit", "index", "version", "outcome"))
                and raw["observer"] == "matched",
                "camera records on the same starts",
            )
            data_key = t["version"] + "/" + t["index"]
            units[t["unit"]].setdefault("camera", {})[data_key] = {
                k: raw[k]
                for k in (
                    "camera_count",
                    "waiting",
                    "redetect",
                    "recovered",
                    "insert",
                    "first_target",
                )
            }
    check.require(not camera, "camera results linked to original trajectories")

    def attach(t, flags, row):
        unit = units[t["unit"]]
        index = t["version"] + "/" + t["index"]
        record = unit.setdefault("conditions", {})
        check.require(index not in record, "one timeline per test assignment")
        record[index] = timeline(t["task"], flags, row)

    check.replays(home, on_test=attach)
    check.require(
        sum(len(u["conditions"]) for u in units.values()) == data["cost"]["test"]["assigned"],
        "physical conditions on every test assignment",
    )
    movies = check.read(home / "movies/manifest.json")
    check.require(movies["result"] == check.digest(files["result.json"]), "movie sample")
    table = {n: check.table(results / (n + ".csv")) for n in ("learning", "totals", "markers")}
    replays = {m: check.read(home / f"replay/{m}.json") for m in ("physics", "policy")}
    return {
        "summary": data,
        "feedback": next_requests(home),
        "system": common,
        "units": units,
        "movies": movies,
        "replays": replays,
        **table,
    }


def gallery(movies):
    """Provide safe, local links even if scripting or the browser's player is unavailable."""
    if not movies:
        return ""
    index = {x["record"]: x["name"] for x in movies["items"]}
    result = []
    visited = set()
    for pair in movies["pairs"]:
        for clip in pair["clips"]:
            name = index[clip["record"]]
            if name in visited:
                continue
            visited.add(name)
            check.require(
                re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*\.[0-9]+-[0-9]+", name),
                "local movie stem",
            )
            label = {"fork": "Обучение", "validation": "Отбор", "test": "Тест"}[pair["stage"]]
            title = (
                f"{label} · {int(pair['case'])}.{int(pair['repeat'])} · "
                f"{clip['version']} · Сцена {int(pair['index'])}"
            )
            result.append(
                f'<a href="movies/{name}.mp4"><img loading="lazy" alt="" '
                f'src="movies/{name}.png">{escape(title)}</a>'
            )
    check.require(len(visited) == len(index), "all recordings linked")
    return "\n".join(result)


def render(data):
    page = TEMPLATE.read_text()
    script = (HERE / "viewer.js").read_text()
    style = (HERE / "viewer.css").read_text()
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    for tag, value in (
        ("__HASH__", sha),
        ("__STYLE__", style),
        ("__SCRIPT__", script),
        ("__GALLERY__", gallery(data.get("movies"))),
        ("__DATA__", encode(data)),
    ):
        check.require(page.count(tag) == 1, "one template " + tag)
        page = page.replace(tag, value)
    return page.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    data = collect()
    blob = render(data)
    if args.save:
        PAGE.write_bytes(blob)
    check.require(PAGE.read_bytes() == blob, "same offline viewer")
    print(PAGE.name, len(blob), "bytes", len(data["movies"]["pairs"]), "pairs")


if __name__ == "__main__":
    main()
