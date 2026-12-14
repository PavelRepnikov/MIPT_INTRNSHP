"""Build the offline D2 playback page from the four verified first-piece traces."""

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

from experiments import records

from . import paired_view

DATA = records.HERE / "results" / "discovery"
TEMPLATE = Path(__file__).with_name("assembly.html")


def series(rows):
    groups = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in ("search", "panel", "slot", "scene"))
        steps = groups[key]
        numeric = [
            float(row[k])
            for k in ("center_xy_mm", "side_margin_mm", "bottom_above_rim_mm", "top_above_rim_mm")
        ]
        if (
            row["native_first"] not in ("0", "1")
            or int(row["action"]) != len(steps) + 1
            or not all(math.isfinite(x) for x in numeric)
        ):
            raise ValueError(f"Different D2 action sequence for {key}")
        steps.append([int(row["native_first"]), *numeric])
    return groups


def page(data=DATA):
    with (data / "assembly-fit.csv").open() as stream:
        groups = series(csv.DictReader(stream))
    cases = []
    for panel, slot, scene in (
        ("validation", 5, 4),
        ("validation", 5, 5),
        ("search", 5, 23),
        ("search", 6, 23),
    ):
        values = groups.pop(("801", panel, str(slot), str(scene)))
        name = f"assembly-801-{slot}-{scene}.mp4"
        if len(values) != 1000 or not any(v[0] for v in values):
            raise ValueError(f"Check D2 receipt for {name}")
        cases.append(
            {
                "name": f"{panel.capitalize()} {scene}",
                "slot": slot,
                "file": name,
                "sha256": records.file_hash(data / name),
                "rows": values,
            }
        )
    if groups:
        raise ValueError("Unrepresented D2 trajectories")
    return paired_view.static_page(TEMPLATE, "__ASSEMBLY_CASES__", cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new HTML file for use beside the recordings")
    args = parser.parse_args()
    content = page()
    with args.output.open("x") as stream:
        stream.write(content)


if __name__ == "__main__":
    main()
