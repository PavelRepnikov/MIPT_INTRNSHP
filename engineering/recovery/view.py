"""Make a local, self-contained view of matched revisions, public frames and assessment starts."""

import argparse
import base64
import difflib
import io
import json
from pathlib import Path

from PIL import Image

from evaluator import protocol as wire
from evaluator import simulator as sim
from report import standalone
from search import logs

from . import check, panels
from . import protocol as p
from .confirmation import view as case_view
from .protocol import require
from .subsets import view as phase_view
from .transfer import view as transfer_view

TEMPLATE = p.HERE / "viewer.html"
OUTPUT = p.HERE / "index.html"


def cameras(path, sensor):
    """Preserve both public RGB arrays exactly, including their original resolution."""
    require(panels.frame(path)["sensor"] == sensor, "camera digest")
    obs = wire.decode(path.read_bytes()[96:], False)
    result = []
    for name in wire.CAMERAS:
        stream = io.BytesIO()
        Image.fromarray(obs.cameras[name].rgb).save(stream, format="PNG")
        result.append("data:image/png;base64," + base64.b64encode(stream.getvalue()).decode())
    return result


def code(obj):
    return obj["definitions"] or (obj["generation"] or {}).get("source", "")


def diff(parent, revision):
    return "\n".join(
        difflib.unified_diff(
            parent.splitlines(),
            revision.splitlines(),
            fromfile="Parent",
            tofile="Revision",
            n=2,
            lineterm="",
        )
    )


def observation(row):
    return [
        row["outcome"],
        int(row["steps"]) if row["steps"] else None,
        row["exception"],
        *[
            (int(row[k]) if row[k] else None)
            for k in ("line", "near", "grasped", "lifted", "entered")
        ],
    ]


def data(root=p.ROOT, *, results=None, demo=False):
    results = results or p.HERE / "results"
    check.verify(root if demo else p.HERE, results=results, demo=demo)
    tables, summary, raw, _ = check.files(results)
    require(summary["registered"]["parents"] > 0, "at least one matched comparison")
    cameras_by_scene = {}
    for row in tables["layouts"]:
        if row["stage"] == "test" or row["panel"]:
            path = root / row["stage"] / sim.PEG / "starts" / (row["scene"] + ".bin")
            cameras_by_scene[row["scene"]] = {
                "availability": row["availability"],
                "flags": [bool(int(row[k])) if row[k] else None for k in panels.FLAGS],
                "images": cameras(path, row["sensor"]) if row["sensor"] else [],
            }
    pairs = {}
    for r in tables["proposals"]:
        if not r["pair"]:
            continue
        slot, arm = r["slot"], r["arm"]
        point = pairs.setdefault(
            slot,
            {
                "pair": int(r["pair"]),
                "slot": int(slot),
                "panel": int(r["panel"]),
                "idea": r["idea"],
                "arms": {},
                "diagnostics": [],
                "assessment": [],
            },
        )
        source = raw[r["source"]]
        text = code(source)
        view = {k: r[k] for k in ("gate", "reason", "finish", "status", "policy", "changed")}
        view.update(
            source=text,
            order=int(r["edit_position"]) if r["edit_position"] else None,
            tokens=int(r["output_tokens"]) if r["output_tokens"] else None,
            diagnostics=[],
            assessment=[],
            prefixes=[],
        )
        if arm != "parent":
            view["diff"] = diff(point["arms"]["parent"]["source"], text) if text else ""
        if arm == "context":
            msg = source["request"]["body"]["messages"][-1]["content"]
            point["supplement"] = json.loads(msg.splitlines()[-1])
        if arm == "parent":
            point["feedback"] = source["feedback"]
        point["arms"][arm] = view
    for table in ("diagnostics", "assessment"):
        for r in tables[table]:
            if r["pair"]:
                point = pairs[r["slot"]]
                if r["arm"] == "parent":
                    point[table].append(r["scene"])
                point["arms"][r["arm"]][table].append(observation(r))
    for r in tables["changes"]:
        prefixes = pairs[r["slot"]]["arms"][r["arm"]]["prefixes"]
        require(int(r["index"]) == 1 + len(prefixes), "prefix alignment")
        prefixes.append(
            [
                int(r[k]) if r[k] else None
                for k in ("common_commands", "common_states", "continuation")
            ]
        )
    clips, repeat = [], None
    if not demo:
        videos = logs.read(p.HERE / "videos/index.json")
        require(videos["assessment"] == summary["receipts"]["test"], "clips")
        clips = videos["clips"]
        require(
            [
                {k: v for k, v in c.items() if k not in ("parent", "revision", "paired")}
                for c in clips
            ]
            == summary["examples"]["selected"],
            "examples",
        )
        require(
            all(c["paired"]["file"] == f"{i:02}-{c['arm']}.mp4" for i, c in enumerate(clips, 1)),
            "local media paths",
        )
        repeat = json.loads((p.HERE / "replication/summary.json").read_bytes())["stages"]
    return {
        "demo": demo,
        "registered": summary["registered"],
        "flow": summary["enrollment"],
        "budget": summary["budget"],
        "clips": clips,
        "repeat": repeat,
        "interventions": None if demo else phase_view.payload(),
        "caseStudy": None if demo else case_view.payload(),
        "preservation": None if demo else transfer_view.payload(),
        "pairs": sorted(pairs.values(), key=lambda r: r["pair"]),
        "layouts": cameras_by_scene,
    }


def build(destination=OUTPUT, *, verify=False, root=p.ROOT, results=None, demo=False):
    require(not demo or destination.resolve() != OUTPUT.resolve(), "rehearsal file")
    html = standalone.page(TEMPLATE.read_text(), data(root, results=results, demo=demo))
    if verify:
        require(destination.read_bytes() == html.encode(), "viewer reproduction")
    else:
        with destination.open("x", encoding="utf-8") as file:
            file.write(html)
    return len(html.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    size = build(
        args.output,
        verify=args.verify,
        root=args.rehearsal or p.ROOT,
        results=args.results,
        demo=bool(args.rehearsal),
    )
    print(size, "bytes")


if __name__ == "__main__":
    main()
