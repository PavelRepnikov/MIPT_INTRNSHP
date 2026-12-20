"""Embed the registered choices, compact paired results and local movie references."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path

from search import logs

from . import design as d
from . import diagnose, summary
from .aperture import publish as aperture
from .pace import publish as pace
from .policy import require
from .route import publish

TEMPLATE = d.HERE / "viewer.html"
MARK = "__JOINT_STUDY__"


def patterns(results, groups):
    with (results / "screening.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    data = {}
    for r in rows:
        group, method, slot = int(r["group"]), r["method"], int(r["slot"])
        entry = groups[group - 1]["methods"][method]["screen"][slot]
        history = data.setdefault(f"{group}/{method}", [])
        require(
            slot == len(history) == entry["slot"]
            and r["policy"] == entry["policy"]
            and r["outcomes"].count("W") == int(r["wins"]) == entry["wins"]
            and len(r["outcomes"]) == entry["starts"],
            "screening marks",
        )
        history.append([r["outcomes"], int(r["first_motion"]), int(r["first_pattern"])])
    require(
        len(rows) == sum(len(m["screen"]) for g in groups for m in g["methods"].values()),
        "screening coverage",
    )
    return data


def schedule(folder, videos, camera):
    """Keep the one-image ablation separate from the chosen estimator's two controls."""
    spec = logs.read(folder / "registration.json")
    test = logs.read(folder / "assessment.json")
    panels = test["data"]["panels"]
    original = panels["original"]
    require(
        spec["original_test"] == videos["aperture"]
        and test["previous"] == logs.digest([logs.digest(spec), videos["pace"]])
        and original["layout"] == [r["layout"] for r in camera["rays"]]
        and original["multi"]["outcomes"] == "".join(r["repaired"] for r in camera["rays"])
        and test["executions"] == sum(r["multi"]["starts"] for r in panels.values() if r),
        "first image study",
    )
    return {**panels, "cost": summary.accounting({"schedule": test})}


def content(folder):
    results = folder / "results"
    report = logs.read(results / "summary.json")
    videos = logs.read(folder / "videos" / "index.json")
    require(videos["assessment"] == report["receipts"]["assessment"], "movie panel")
    for item in videos["videos"].values():
        path = folder / "videos" / item["file"]
        require(
            path.is_file() and sha256(path.read_bytes()).hexdigest() == item["sha256"],
            "movie bytes",
        )
    strategies = logs.read(results / "strategies.json")["proposals"]
    plan, stages = summary.load()
    require(report["receipts"] == {k: logs.digest(r) for k, r in stages.items()}, "sealed results")
    final = stages["assessment"]["data"]
    tables, methods = summary.tables(plan, stages)
    require(methods == report["methods"], "method summaries")
    layout = {}
    with (results / "mechanics.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):

            def value(k, r=row):
                return int(r[k]) if r[k] else None

            if row["name"] == "selected":
                layout[row["seed"]] = {"opening": row["opening"]}
            layout[row["seed"]][row["name"]] = [
                row["category"],
                value("steps"),
                value("first_difference_from_selected"),
                value("eligible_after"),
                value("entered"),
                value("camera_last5"),
            ]
    require(list(map(int, layout)) == plan["assessment"], "layout order")
    conditional = publish.content()
    routing, route_tables = publish.tables(*conditional)
    require(routing == logs.read(folder / "route/results/summary.json"), "camera choice results")
    camera = aperture.materials(folder / "aperture", videos)
    return {
        "opening": camera,
        "schedule": schedule(folder / "aperture/schedule", videos, camera),
        "timing": pace.materials(folder / "pace", videos),
        "selector": {
            "report": routing,
            "library": route_tables["library"],
            "inputs": conditional[2]["data"]["features"],
            "routed": conditional[2]["data"]["routed"],
        },
        "labels": summary.LABEL,
        "methodNames": summary.METHOD,
        "failure": diagnose.FAILURE,
        "report": report,
        "movies": videos,
        "strategies": strategies,
        "seeds": plan["assessment"],
        "search": stages["search"]["data"]["groups"],
        "patterns": patterns(results, stages["search"]["data"]["groups"]),
        "refine": stages["refine"]["data"],
        "assessment": final,
        "layout": layout,
        "cost": tables["cost"],
        "start": plan["start"],
        "prior": plan["incumbent"],
    }


def render(data):
    raw = TEMPLATE.read_text()
    require(raw.count(MARK) == 1, "one data element")
    encoded = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    encoded = encoded.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    return raw.replace(MARK, encoded).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=d.HERE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    html = render(content(args.folder))
    path = args.folder / "index.html"
    if args.verify:
        require(path.read_bytes() == html, "published viewer")
    else:
        path.write_bytes(html)
    print(f"{path.name} · {len(html):,} bytes")


if __name__ == "__main__":
    main()
