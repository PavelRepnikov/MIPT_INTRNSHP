"""Build the offline pickup explorer from the committed tables and paired clips."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path

from search import logs

from .. import diagnose
from ..pace.retention import BEFORE
from ..policy import require
from . import ablate, publish, search
from . import design as d

TEMPLATE = d.HERE / "viewer.html"
MARK = "__PICKUP_DATA__"


def content(folder):
    results = folder / "results"
    summary = logs.read(results / "summary.json")
    videos = logs.read(folder / "videos/index.json")
    lock, selection, test = publish.content()
    fields = logs.read(ablate.RECEIPTS["assessment"])
    data = selection["data"]
    require(
        summary["registration"] == logs.digest(lock)
        and summary["selection"] == logs.digest(selection)
        and summary["assessment"] == logs.digest(test) == videos["assessment"]
        and summary["ablation"] == logs.digest(fields)
        and summary["preferred"] == test["data"]["preferred"],
        "pickup viewer sources",
    )
    for item in videos["videos"].values():
        path = folder / "videos" / item["file"]
        require(
            path.parent == folder / "videos"
            and sha256(path.read_bytes()).hexdigest() == item["sha256"],
            "pickup movie bytes",
        )
    layout = []
    with (results / "test.csv").open(newline="") as stream:
        for i, (r, seed) in enumerate(
            zip(csv.DictReader(stream), lock["plan"]["assessment"], strict=True)
        ):
            x = [int(r["volume_cm3"]), int(r["reach_mm"])]
            require(
                int(r["layout"]) == i + 1
                and int(r["seed"]) == seed
                and x == test["data"]["features"][i]
                and all(r[k] == row["outcomes"][i] for k, row in test["data"]["policies"].items())
                and all(
                    search.choose(data["rules"][k], x) == int(r[k + "_slot"])
                    for k in ("single", "double")
                ),
                "pickup display layout",
            )
            layout.append(
                {
                    "seed": seed,
                    "x": x,
                    "length": float(r["length_mm"]) if r["length_mm"] else None,
                    "width": float(r["width_mm"]) if r["width_mm"] else None,
                    "stage": {k: r[k + "_stage"] for k in publish.LABELS},
                    "steps": {k: int(r[k + "_steps"]) for k in publish.LABELS},
                }
            )
    with (results / "ablation.csv").open(newline="") as stream:
        baseline = test["data"]["policies"]["parent"]
        for r, expected in zip(
            csv.DictReader(stream), publish.restored_rows(fields, baseline), strict=True
        ):
            item = layout[int(r["layout"]) - 1]
            require(
                r == {k: str(v) for k, v in expected.items()}
                and item["seed"] == int(r["seed"])
                and "restore" not in item,
                "displayed field comparisons",
            )
            item["restore"] = {k: r["restore_" + k] for k in summary["fields"]}
    readings = {}
    with (folder / "carry.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            n = int(row["layout"])
            require(int(row["seed"]) == layout[n - 1]["seed"], "pickup trace layout")
            readings.setdefault(n, {})[row["program"]] = [
                [int(row[f"held_{t}"]), float(row[f"down_deg_{t}"]), int(row[f"fit_{t}"] or 0)]
                if row[f"held_{t}"]
                else None
                for t in BEFORE
            ]
    require(
        len(readings)
        == sum(
            r["starts"]
            for r in summary["branches"]
            if r["rule"] == "double" and r["measurement"] != "unchanged"
        )
        and all(set(pair) == {"parent", "double"} for pair in readings.values()),
        "displayed pickup checkpoints",
    )
    require(
        set(readings) == {i for i, item in enumerate(layout, 1) if "restore" in item},
        "same activated sample",
    )
    return {
        "summary": summary,
        "layouts": layout,
        "labels": publish.LABELS,
        "status": diagnose.FAILURE,
        "census": {k: data["census"][k] for k in ("wins", "starts")},
        "history": list(publish.history(data)),
        "calibration": [[r["slot"], r["wins"], r["starts"]] for r in data["calibration"]],
        "validation": {k: r["starts"] for k, r in data["validation"].items()},
        "readings": readings,
        "before": BEFORE,
        "videos": videos,
    }


def render(data):
    template = TEMPLATE.read_text()
    require(template.count(MARK) == 1, "one pickup payload")
    encoded = json.dumps(data, allow_nan=False, ensure_ascii=True, separators=(",", ":"))
    safe = encoded.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    return template.replace(MARK, safe).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=d.HERE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = args.folder / "index.html"
    raw = render(content(args.folder))
    if args.verify:
        require(output.read_bytes() == raw, "exact pickup viewer")
    else:
        output.write_bytes(raw)
    print(f"{output.name} · {len(raw):,} bytes")


if __name__ == "__main__":
    main()
