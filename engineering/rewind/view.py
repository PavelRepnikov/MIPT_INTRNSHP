"""Build the offline case browser from the published tables and recording manifest."""

import argparse
import csv
import json
import lzma
from hashlib import sha256
from pathlib import Path

from report.approach import gap_mm
from search import logs

from . import contacts, direct, export, forward, movies, projection, retreat
from . import design as d

VIEWER = d.HERE / "index.html"
TEMPLATE = d.HERE / "viewer.html"
MARK = "__EVIDENCE_JSON__"


def decode(value):
    if not value:
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def rows(name, directory=export.DEST):
    with (directory / f"{name}.csv").open() as f:
        return [{k: decode(v) for k, v in row.items()} for row in csv.DictReader(f)]


def zero_target(cases, stats):
    """Keep the one-factor check distinct from the original 32 movement columns."""
    saved = logs.read(retreat.DEST / "summary.json")
    trials = rows("paired", retreat.DEST)
    blob = (retreat.DEST / retreat.ARCHIVE).read_bytes()
    d.require(
        saved["binding"]["assessment"] == stats["cost"]["assessment"]["digest"]
        and saved["binding"]["chosen"] == stats["search"]["selected"]
        and saved["episodes_sha256"] == sha256(blob).hexdigest()
        and saved["summary"] == retreat.summary(trials),
        "backward target comparison",
    )
    index = {(c["parent"], c["scene"]): c for c in cases}
    triggered = [row for row in trials if row["trigger"] is not None]
    with lzma.open(retreat.DEST / retreat.ARCHIVE) as stream:
        packets = json.load(stream)
    for row, packet in zip(triggered, packets, strict=True):
        if row["group"] != "development":
            continue
        p, scene = row["parent"], row["scene"]
        c = index.pop((p, scene))
        record = packet["result"]
        gap = [round(gap_mm(x, record["radius"]), 4) for x in record["tip"]]
        t = row["trigger"]
        d.require(
            packet["start"] == ["screen", p, scene]
            and gap[:t] == c["gap"]["prefix"]
            and c["selected"] == row["selected"]
            and len(gap) == row["steps"],
            "zero target timeline",
        )
        c["zero"] = {
            "suffix": gap[t:],
            "steps": len(gap),
            "win": row["zero_shift"],
            "axial": row["zero_shift_axial_mm"],
            "selected": row["selected_axial_mm"],
        }
    d.require(not index, "missing zero target trajectory")
    return saved["summary"]


def evidence():
    stats = json.loads((export.DEST / "summary.json").read_bytes())
    summary = logs.read(forward.OUT)
    repeat = logs.read(direct.DEST)
    videos = logs.read(movies.OUT / "index.json")
    forces = logs.read(contacts.OUT / "index.json")
    d.require(
        videos["selection"] == stats["cost"]["search"]["digest"]
        and repeat["binding"]["selection"] == videos["selection"]
        and summary["binding"]["assessment"] == stats["cost"]["assessment"]["digest"]
        and forces["binding"]["assessment"] == summary["binding"]["assessment"]
        and forces["summary"]["by_group"] == contacts.counts(rows("trials", contacts.OUT)),
        "viewer study identity",
    )
    cases = development(videos)
    reach = projection.load()
    for group in ("seen", "new"):
        panel = stats["transfer"][group]
        d.require(
            reach[group]["all"]["starts"] == panel["triggers"]
            and reach[group]["all"]["wins"] == panel["selected"]["gains"],
            "projection coverage",
        )
    return {
        "stats": stats,
        "forward": summary["summary"],
        "direct": repeat["summary"],
        "retreat": zero_target(cases, stats),
        "contacts": {**forces["summary"], "seconds": forces["seconds"]},
        "projection": reach,
        "cases": cases,
        "moves": rows("movements"),
        "controllers": rows("controllers"),
        "patience": rows("patience"),
        "videos": videos["examples"],
    }


def development(videos):
    with lzma.open(export.DEST / "distances.json.xz") as f:
        distances = json.load(f)
    cases = rows("cases")
    windows = {
        (r["parent"], r["scene"]): r
        for r in json.loads((export.DEST / "warnings.json").read_bytes())
    }
    by_key = {}
    counts = {}
    for case in cases:
        p = case["parent"]
        counts[p] = counts.get(p, 0) + 1
        case["number"] = counts[p]
        case["key"] = f"{p}/{case['scene']}"
        case["winners"] = (
            [int(m) for m in str(case["winners"]).split()] if case["winners"] is not None else []
        )
        case["gap"] = distances[case["key"]]
        warning = windows.pop((p, case["scene"]))
        d.require(warning["trigger"] == case["trigger"], "public timeline")
        obs = warning["observations"]
        case["camera"] = {
            "tip": [frame[2][0] for frame in obs["frames"]],
            "inward": [
                100 * sum(x * a for x, a in zip(action[:3], obs["axis"], strict=True))
                for action in warning["actions"]
            ],
            "pushes": warning["forward_requests"],
            "advance": warning["tip_advance_mm"],
        }
        case["results"] = {}
        by_key[case["key"]] = case
    for r in rows("search"):
        case = by_key[f"{r['parent']}/{r['scene']}"]
        m = r["move"]
        suffix = case["gap"]["suffixes"][str(m)]
        d.require(
            case["trigger"] == r["trigger"] == len(case["gap"]["prefix"])
            and r["steps"] == len(suffix) + r["trigger"]
            and r["win"] == int(m in case["winners"]),
            "viewer timeline",
        )
        case["results"][m] = {
            k: r[k] for k in ("outcome", "steps", "changed", "refit", "nearest_mm", "closest_step")
        }
    d.require(
        not windows and len(by_key) == 40 and all(len(r["results"]) == 33 for r in cases),
        "viewer cases",
    )
    for item in videos["examples"]:
        case = by_key[f"{item['parent']}/{item['scene']}"]
        d.require(case["trigger"] == item["trigger"], "clip origin")
        for clip in item["clips"]:
            result = case["results"][clip["move"]]
            d.require(
                (result["steps"] + 1, result["outcome"]) == (clip["frames"], clip["outcome"]),
                "clip outcome",
            )
    return cases


def render(data):
    template = TEMPLATE.read_text()
    d.require(template.count(MARK) == 1, "viewer template")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace(MARK, payload).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=VIEWER)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = evidence()
    page = render(data)
    if args.verify:
        d.require(args.out.read_bytes() == page, "viewer reproduction")
    else:
        args.out.write_bytes(page)
    print("Viewer", len(page), "bytes ·", logs.digest(data))


if __name__ == "__main__":
    main()
