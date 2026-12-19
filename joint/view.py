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
from .policy import require
from .route import publish

TEMPLATE = d.HERE / "viewer.html"
MARK = "__JOINT_STUDY__"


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
    _, selection, primary, repair = aperture.content()
    extra = logs.read(folder / "aperture/results/summary.json")
    rays = logs.read(folder / "aperture/rays.json")
    require(
        extra["assessment"] == logs.digest(repair) == rays["assessment"] == videos["aperture"]
        and extra["training"] == logs.digest(selection)
        and extra["primary"] == logs.digest(primary) == videos["assessment"]
        and [row["seed"] for row in rays["examples"]] == repair["data"]["eligible"]
        and rays["program"] == repair["data"]["policies"]["selected"]["policy"],
        "same guarded estimator",
    )
    return {
        "opening": {"report": extra, "rays": rays["examples"]},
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
