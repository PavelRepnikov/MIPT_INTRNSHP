"""Check for exact reuse across the peg studies. Do not infer independence from hashes."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .recount import NOT_EXECUTED, STAGES, TASK, load, locked, require

HERE = Path(__file__).resolve().parent
NEW = "peg-quartets-v1"
STUDIES = ("autonomous-v1", "peg-feedback-v1", NEW)
DEVELOPMENT = (
    "leader-check-v1",
    "peg-refit-v1",
    "archive-race-v1",
    "peg-uptake-v1",
    "selection-transfer-v1",
    "peg-feedback-removal-v1",
    "peg-feedback-archive-v1",
    "peg-deployment-v1",
)


def panel(folder, assigned=None):
    """Read one completed trace per scene. A charged gap cannot supply a layout."""
    expected = {p.stem for p in (folder / "starts").glob("*.bin")}
    if assigned is None:
        require(expected, f"missing reset panel in {folder}")
    else:
        seeds = set(map(str, assigned))
        require(folder.is_dir() and expected <= seeds, "unexpected reset panel")
        expected = seeds
    found = {}
    for path in sorted(folder.rglob("[0-9]*.json")):
        scene = path.stem
        if not scene.isdigit() or scene in found:
            continue
        record = locked(path)
        if record == {"interrupted": True}:
            continue
        ep = record["episode"]
        require(
            ep["task"] == TASK and str(ep["seed"]) == scene and scene in expected,
            f"scene identity in {path}",
        )
        found[scene] = ep["layout_hash"]
    return {scene: found.get(scene) for scene in sorted(expected, key=int)}


def registered(project):
    for folder, name in zip(("study", "wrist", "quartet"), STUDIES, strict=True):
        p = locked(project / folder / "registration.json")["plan"]["panels"][TASK]
        for stage in STAGES:
            yield f"{name}/{stage}", p[stage]


def collect(runs):
    assigned = dict(registered(runs.parent))
    assigned.update({f"{name}/development": None for name in DEVELOPMENT})
    return {k: panel(runs / k / TASK, seeds) for k, seeds in assigned.items()}


def layout_summary(panels):
    new, old = {}, {}
    for name, items in panels.items():
        by_panel = new if name.split("/")[0] == NEW else old
        for scene, layout in items.items():
            if layout is not None:
                by_panel[name, scene] = layout
    old_ids = {k[1] for k in old}
    old_hashes = set(old.values())
    return {
        "unobserved": sum(v is None for p in panels.values() for v in p.values()),
        "earlier_observations": len(old),
        "earlier_seeds": len(old_ids),
        "earlier_distinct_layouts": len(old_hashes),
        "observations": len(new),
        "distinct_layouts": len(set(new.values())),
        "seed_overlap": sorted({k[1] for k in new} & old_ids),
        "layout_overlap": sorted(set(new.values()) & old_hashes),
    }


def programs(slots, earlier):
    """Exclude the intentional second use of each founder reply."""
    live = [r for r in slots if r["origin"] == "live" and r["policy"]]
    result = {"assembled": len(live), "prior_distinct_sources": len(earlier)}
    for key in ("policy", "syntax"):
        sets = defaultdict(set)
        for row in live:
            require(row[key], key)
            sets[row[key]].add(int(row["group"]))
        result[key] = {
            "distinct": len(sets),
            "across_groups": {k: sorted(v) for k, v in sets.items() if len(v) > 1},
        }
        if key == "policy":
            result["earlier_matches"] = sorted(sets.keys() & earlier)
    return result


def summarize(root, flat, panels):
    require(
        panels.keys()
        == {f"{k}/{s}" for k in STUDIES for s in STAGES}
        | {f"{k}/development" for k in DEVELOPMENT},
        "set of studies",
    )
    earlier = set()
    for path in ("wrist/results/slots.csv", "report/results/registered/proposals.csv"):
        with (root.parent / path).open(newline="") as stream:
            for r in csv.DictReader(stream):
                if r.get("task", TASK) == TASK and r["policy"]:
                    earlier.add(r["policy"])
    for name, assigned in registered(root.parent):
        require(panels[name].keys() == set(map(str, assigned)), name + " scene IDs")
    for e in flat["episodes"]:
        if e["outcome"] in NOT_EXECUTED:
            require(not e["layout"], "unexpected geometry on an unrecorded position")
        else:
            require(
                e["layout"] and panels[f"{NEW}/{e['stage']}"][e["scene"]] == e["layout"],
                "physical layout of recorded episode",
            )
    return {
        "panels": panels,
        "layouts": layout_summary(panels),
        "programs": programs(flat["slots"], earlier),
    }


def verify(root, flat, *, journals=False):
    data = json.loads((root / "overlap.json").read_text())
    panels = collect(root.parent / "runs") if journals else data["panels"]
    require(data == summarize(root, flat, panels), "physical layout or program overlap")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create from all restored journals")
    parser.add_argument("--journals", action="store_true", help="Recompute every layout hash list")
    args = parser.parse_args()
    flat, _, _ = load(HERE / "results")
    if args.write:
        data = summarize(HERE, flat, collect(HERE.parent / "runs"))
        with (HERE / "overlap.json").open("x") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
    data = verify(HERE, flat, journals=args.journals)
    print(json.dumps({k: data[k] for k in ("layouts", "programs")}, indent=2))


if __name__ == "__main__":
    main()
