"""Build the offline experiment log using verified data. No resolution of external URLs."""

import argparse
import base64
import hashlib
import json
import re
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import cameras, cap, check, goals, refits, transfer, windows

PAGE = HERE / "index.html"
TEMPLATE = HERE / "viewer.html.in"
COLUMNS = (
    "steps",
    "seed",
    "success",
    "fault",
    "H",
    "lift",
    "next",
    "second_lift",
    "hold",
    "run",
    "witness",
    "effect",
    "run_at",
    "witness_at",
    "effect_at",
    "samples",
    "checks",
    "after_checks",
    "line",
)
REACH = (
    "report_at",
    "report_steps",
    "edit_hit",
    "branch_hit",
    "camera_at",
    "camera_later",
    "camera_after_run",
)


def encode(value):
    """Keep arbitrary response text inert in the embedded JSON script element."""
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return text.translate({ord(c): rf"\u{ord(c):04x}" for c in "<>&"})


def pack(t, reach):
    row = [int(t[k]) if t[k] else None for k in COLUMNS]
    row.extend(int(reach[k]) if reach.get(k) else None for k in REACH)
    row.extend(t[k] for k in ("outcome", "status", "error"))
    row.extend([reach.get("hit"), reach.get("status")])
    row.append([int(t["step_" + k] or 0) for k in check.TAGS[t["task"]]])
    return row


def proposal(row, req, call, bet):
    _, user = req["body"]["messages"]
    text = user["content"]
    sample = json.loads(text.split("\n\nExamples\n", 1)[1].split("\n\nSource ", 1)[0])
    return {
        "name": row["name"],
        "turn": row["turn"],
        "arm": row["arm"],
        "parent": row["parent"],
        "declared": row["declared"],
        "base": row["base"],
        "slot": int(call["slot"]),
        "in": int(call["input_tokens"] or 0),
        "out": int(call["output_tokens"] or 0),
        "prompt": text,
        "examples": sample,
        "report": row["reports"],
        "forecast": bet,
        "reuse": call["mentions_X"] == "1",
        **{
            k: req[k] for k in ("local", "aliases", "latest", "sample", "fallback", "shown", "cuts")
        },
    }


def movie_data(home):
    manifest = check.read(home / "movies/manifest.json")
    check.require(
        manifest["result"] == check.digest(check.read(home / "receipts/result.json")),
        "movies from this result",
    )
    clips = {}
    for c in manifest["items"]:
        name = c["name"]
        check.require(
            re.fullmatch(r"c\d+-(fork|validation|test)-\d+-[A-H]\.[012]-\d{3}", name),
            "safe movie stem",
        )
        for suffix, key in (("mp4", "sha256"), ("png", "still_sha256")):
            path = home / "movies" / f"{name}.{suffix}"
            check.require(check.sha(path.read_bytes()) == c[key], "movie file")
        clips[c["record"]] = {k: c[k] for k in ("name", "steps", "still", "hz", "hand", "declared")}
    for pair in manifest["pairs"]:
        check.require(
            len(pair["clips"]) == 2
            and all(
                c["record"] in clips and c["seed"] == pair["seed"] and c["unit"] == pair["unit"]
                for c in pair["clips"]
            ),
            "matched films",
        )
    return {"pairs": manifest["pairs"], "clips": clips}


def priced(files, results, table, common=()):
    """Rebuild the prices' exact prompt hashes before showing offline rows."""
    timed = table in ("intervals", "combined")
    source = "intervals" if timed else table
    data = check.read(results / (source + ".json"))
    ledger_name = {"maps": "map", "intervals": "interval"}.get(table, table)
    ledger = files["manifest.json"]["design"]["ledger"]
    by_slot = {}
    for r in check.table(results / (ledger_name + "_cost.csv")):
        key = r["slot"]
        req = files[ledger[int(key) - 1] + "/request.json"]
        body = req["body"]
        first, user = body["messages"]
        text, mark, parent = user["content"].rpartition("\n\nRecommended parent\n")
        check.require(key not in by_slot and mark and parent == req["local"], "offline source")
        pair = data["by_slot"][key]
        if table == "combined":
            text += "".join("\n" + extras[key]["appendix"] for extras in common)
            prefix = {**body, "messages": [first, {**user, "content": text + mark + parent}]}
            check.require(check.digest(prefix) == r["common_hash"], "common feedback")
        for mode in ("event", "random") if timed else ("expanded",):
            block = pair[mode] if timed else pair
            check.require(req["latest"] == block["experiment"], "same predecessor")
            payload = json.dumps(block, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            message = text + "\n" + data["note"] + payload + mark + parent
            updated = {**body, "messages": [first, {**user, "content": message}]}
            check.require(
                check.digest(updated) == r[mode + "_hash"]
                and len(json.dumps(updated).encode()) == int(r[mode + "_bytes"]),
                "exact offline message",
            )
        by_slot[key] = r if table == "combined" else {**pair, "pricing": r}
        if not timed:
            by_slot[key]["appendix"] = data["note"] + payload
    check.require(by_slot.keys() == data["by_slot"].keys(), "all offline prices")
    return by_slot


def deviations(directory, trials):
    """Include the new execution for every discrepancy, without overwriting the first one."""
    meta = check.read(directory / "policy.json")
    rows = {r["record"]: r for r in check.table(directory / "policy.csv") if r["match"] == "False"}
    actual = [t for t in trials if t["distinct"] == "1" and t["outcome"] != "interrupted"]
    output = []
    for t, name, detail in check.batches(directory, "policy", meta, actual):
        if "new" not in detail:
            continue
        row = rows.pop(name)
        ep = detail["new"]["episode"]
        n, m = int(t["steps"]), len(ep["actions"])
        check.require(
            row["repeat_outcome"] == ep["outcome"]
            and row["repeat_steps"] == str(m)
            and ep["seed"] == int(t["seed"])
            and row["commands"] in ("same_commands", "length_only", "command_change"),
            "repeated execution for the same start",
        )
        if row["commands"] == "length_only":
            check.require(
                n != m and row["first_action_difference"] == str(min(n, m)), "different stop time"
            )
            if row["same_prefix_states"] == "True":
                check.require(
                    row["first_state_difference"] == str(min(n, m) + 1),
                    "matching states through common actions",
                )
        output.append(
            {
                "case": int(t["case"]),
                "v": t["version"],
                "phase": t["stage"],
                "i": int(t["index"]),
                "original": n,
                "repeat": m,
                "outcome": t["outcome"],
                "new": ep["outcome"],
                "error": ep.get("error_type"),
                "commands": row["commands"],
                "prefix": row["same_prefix_states"] == "True",
                "same": row["same_success"] == "True",
            }
        )
    check.require(
        not rows and len(output) + meta["summary"]["match"] == len(actual),
        "all replay discrepancies",
    )
    return output


def collect(home=HERE):
    audit = check.verify(home)
    results, repeat = home / "results", home / "replay"
    movies = movie_data(home)
    clip = cap.read(home)
    gripper = goals.audit(home)
    timelines, masks, tracker = {}, {}, {}
    observations, _ = refits.audit(home)
    scores, controls, targets, probes = transfer.audit(home, include_probes=True)
    for o in observations:
        tracker.setdefault(o["record"], []).append(
            [o[k] for k in ("step", "first_pose", "same_pose", "points", "kept", "line")]
        )

    def attach(t, detail):
        # The same condition mask can describe many observations. Only store changes.
        key = t["record"]
        conditions, lines = goals.observe(t, detail)
        coverage = [[step, masks.setdefault(h, len(masks))] for step, h in lines]
        timelines[key] = [
            conditions,
            gripper[key],
            coverage,
            tracker.get(key),
            key == clip["record"],
            goals.lifts(t["task"], bytes.fromhex(detail["frames"])),
        ]
        if key == clip["record"]:
            # This extra example is kept separate from all systematic pairs.
            check.require(
                conditions[-1] == [clip["still"], 15] and all(v != 15 for _, v in conditions[:-1]),
                "continuous missing release in cap example",
            )
        if c := movies["clips"].get(t["record"]):
            c["states"] = detail["frames"]
            c["reach"] = detail.get("reach", {}).get("changes", [])

    repeats, reports = cameras.audit(home, on_physics=attach)
    check.require(all("states" in c for c in movies["clips"].values()), "matched movie timelines")
    files = check.read(results / "journal.json")["files"]
    summary = check.read(results / "summary.json")
    check.require(
        audit["assignment"] == summary["primary"]["assignment_test"], "reported assignment test"
    )
    design = files["manifest.json"]["design"]
    calls = {(r["unit"], r["name"]): r for r in check.table(results / "calls.csv")}
    bets = {r["slot"]: r for r in check.table(results / "forecast.csv")}
    sites = check.read(repeat / "sites.json")
    reach = {r["record"]: r for r in check.table(repeat / "reach.csv")}
    sources = {x["case"]: x for x in check.read(home / "archive.json")["cases"]}
    by_path = {}
    system = set()
    for path, u in sorted(design["units"].items()):
        rows = check.stamp(files, path, u, "fork")["data"]["rows"]
        item = {
            **{k: u[k] for k in ("case", "task", "repeat", "donor")},
            "slot": sources[u["case"]]["slot"],
            "path": path,
            "programs": {},
            "calls": [],
            "picks": files["choices.json"]["choices"][path]["new"],
            "panels": {p: {} for p in check.PHASES},
        }
        for k, r in sorted(rows.items()):
            item["programs"][k] = {
                **{f: r[f] for f in ("claims", "arm", "turn", "text", "problem")},
                "versions": [v["name"] for v in r["versions"]],
                "sites": sites[path].get(k, {}).get("sites", []),
                "eligible": sites[path].get(k, {}).get("eligible", 0),
            }
            if r["arm"] == "anchor":
                continue
            req = files[f"{path}/requests/{k}/request.json"]
            system.add(req["body"]["messages"][0]["content"])
            c = calls[path, k]
            item["calls"].append(proposal(r, req, c, bets[c["slot"]]))
        by_path[path] = item
    trials = check.table(results / "trials.csv")
    _, measurements = windows.audit(results, trials)
    for t in trials:
        panels = by_path[t["unit"]]["panels"][t["stage"]]
        group = panels.setdefault(t["version"], [])
        check.require(len(group) + 1 == int(t["index"]), "scene order")
        window = measurements.get(t["record"], {})
        samples = [[tick, *values] for tick, values in window.items()]
        trace = timelines.get(t["record"])
        check.require((trace is None) == (t["outcome"] == "interrupted"), "available timeline")
        group.append(
            [*pack(t, reach.get(t["record"], {})), samples, reports.get(t["record"]), trace]
        )
    check.require(len(system) == 1, "one common contract")
    tables = {
        key: check.table(results / (key + ".csv"))
        for key in ("totals", "signals", "learning", "budget", "delivery", "overlap")
    }
    shown = [
        r
        for r in check.table(results / "exposure_groups.csv")
        if r["task"] == "all" and r["arm"] == "all" and r["phase"] in ("first", "later")
    ]
    sensors = priced(files, results, "availability")
    maps = priced(files, results, "maps")
    return {
        "verified": audit,
        "replay": repeats,
        "deviations": deviations(repeat, trials),
        "summary": summary,
        "system": system.pop(),
        "units": list(by_path.values()),
        "tags": check.TAGS,
        "fields": [
            *COLUMNS,
            *REACH,
            "outcome",
            "status",
            "error",
            "hit",
            "observer",
            "marks",
            "window",
            "cameras",
            "timeline",
        ],
        "patterns": list(masks),
        "cap": {k: clip[k] for k in ("hand", "steps", "hz", "still")},
        "movies": movies,
        "decoding": {
            "scores": scores,
            "probes": probes,
            "controls": controls,
            "n_validation": sum(1 for r in targets if r["stage"] == "validation" and r["eligible"]),
        },
        "exposure": shown,
        "intervals": priced(files, results, "intervals"),
        "availability": sensors,
        "maps": maps,
        "combined": priced(files, results, "combined", (maps, sensors)),
        **tables,
    }


def gallery(data):
    entries = []
    for c in data["movies"]["clips"].values():
        key = escape(c["name"], quote=True)
        entries.append(
            f'<span><a href="movies/{key}.mp4">{key}</a> · '
            f'<a href="movies/{key}.png" aria-label="Кадр из {key}">кадр</a></span>'
        )
    return "\n".join(entries)


def render(data):
    page = TEMPLATE.read_text()
    script = (HERE / "viewer.js").read_text()
    style = (HERE / "viewer.css").read_text()
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    for tag, value in (
        ("__HASH__", sha),
        ("__STYLE__", style),
        ("__SCRIPT__", script),
        ("__GALLERY__", gallery(data)),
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
    content = render(data)
    if args.save:
        PAGE.write_bytes(content)
    check.require(PAGE.read_bytes() == content, "same offline viewer")
    print(PAGE.name, len(content), "bytes", len(data["movies"]["pairs"]), "pairs")


if __name__ == "__main__":
    main()
