"""Build the offline viewer from verified tables and public challenge frames."""

import argparse
import difflib
import json
from collections import defaultdict
from pathlib import Path

from recovery.view import cameras
from report import standalone

from . import check, details, exposure, planning, trajectory
from .case import design as case
from .evidence import STUDIES
from .scoring import GAP, WIN, motion, require
from .sourcecheck import HERE, compressed, read

VIEWER = HERE / "viewer.html"
OUTPUT = HERE / "index.html"
CODES = {
    WIN: "S",
    "truncated": "T",
    "step_limit": "L",
    "terminated": "E",
    "policy_error": "F",
    "policy_timeout": "P",
    "invalid_action": "I",
    GAP: "?",
    "unavailable": "-",
}


def delta(old, part):
    return "\n".join(
        difflib.unified_diff(
            old.splitlines(),
            part.splitlines(),
            fromfile="Original perception",
            tofile="Proposed perception",
            n=3,
            lineterm="",
        )
    )


def series(seq, parent, names, geometry):
    """Emit states and costs in assessment order. Keep every unknown explicit."""
    same = []
    for a, b in zip(parent, seq, strict=True):
        if GAP in (a["outcome"], b["outcome"]):
            same.append("?")
        elif motion(a, b):
            same.append("=")
        elif 0 < a["steps"] < b["steps"] and b["prefix"] == a["motion"]:
            same.append("+")
        else:
            same.append("!")
    first = seq[0]
    return {
        "source": names,
        "policy": first["policy"],
        "outcomes": "".join(CODES[r["outcome"]] for r in seq),
        "steps": [r["steps"] for r in seq],
        "motion": "".join(same),
        "errors": {str(r["index"]): [r["exception"], r["line"]] for r in seq if r["exception"]},
        "nearest": geometry,
    }


def calls(slot, records, choices, parent, span, control):
    before = "".join(parent.splitlines(keepends=True)[span[0] - 1 : span[1]])
    attempts = []
    for item in records:
        request = item["request"]
        arm, i = request["arm"], request["round"]
        require(request["slot"] == slot, "display call")
        part = item["definition"]
        reply = item["response"]["generation"] or {}
        info = control[slot, arm, i]
        rules = ("open", "wrapped") if arm == "open" else ("focused",)
        candidates = {}
        for rule in rules:
            candidate = choices["proposals"][f"{rule}{i}"]
            after = candidate["outcomes"]
            codes = [CODES[x] for x in after]
            if candidate["policy"] and len(codes) < 8:
                codes.append("?")
            candidates[rule] = {
                "gate": candidate["gate"],
                "picked": choices["choices"][rule] == i,
                "outcomes": "".join(codes).ljust(8, "-"),
            }
        attempts.append(
            {
                "arm": arm,
                "round": i,
                "status": info["status"],
                "reason": info["reason"],
                "tokens": reply.get("output_tokens"),
                "text": reply.get("source", ""),
                "delta": delta(before, part) if part else "",
                "candidates": candidates,
            }
        )
    prompts = {
        r["request"]["arm"]: r["request"]["body"]["messages"]
        for r in records
        if r["request"]["round"] == 1
    }
    return {"span": span, "original": parent, "attempts": attempts, "prompts": prompts}


def context(base):
    src = compressed(base / "results" / "sources.json.xz")
    if base != HERE:
        raw = src["sources"]["parent"]
        lo, hi = src["span"]
        before = "".join(raw.splitlines(keepends=True)[lo - 1 : hi])
        return {
            case.SLOT: {
                "family": "Recovery / 170",
                "original": raw,
                "span": [lo, hi],
                "edit": src["definition"],
                "delta": delta(before, src["definition"]),
                "guard": src["sources"]["guard"],
            }
        }, {}
    census = {r["slot"]: r for r in read(base / "catalogue.json")["parents"]}
    parents = compressed(base / "parents.json.xz")
    choices = read(base / "deployment.json")["data"]
    control = {(call["slot"], call["arm"], call["round"]): call for call in choices["calls"]}
    records = defaultdict(list)
    for r in src["records"]:
        records[r["request"]["slot"]].append(r)
    trials = defaultdict(list)
    for item in check.table(base / "results" / "parents.csv.xz"):
        slot = int(item["slot"])
        if slot in records:
            trials[slot].append(check.row(item))
    details_by_slot = {}
    frames = set()
    for choice in choices["decisions"]:
        slot = choice["slot"]
        row = census[slot]
        original = parents[row["policy"]]
        challenge = trials[slot]
        frames.update(r["scene"] for r in challenge)
        details_by_slot[slot] = {
            "family": row["family"],
            "control": row["win"]["scene"],
            "challenge": [
                {
                    "scene": r["scene"],
                    "value": CODES[r["outcome"]],
                    "line": r["line"],
                    "exception": r["exception"],
                }
                for r in challenge
            ],
            "choices": choice["choices"],
            **calls(slot, records[slot], choice, original, src["spans"][str(slot)], control),
        }
    return details_by_slot, frames


def movie_gaps(clip, episodes, coordinates):
    """Keep one physical measurement per command. Reset and held frames have no samples."""
    grid = clip["grid"]
    tracks = {}
    for role in grid["roles"]:
        program = clip["programs"][role]
        row = episodes[clip["slot"], clip["index"], role]
        gaps = trajectory.distances(coordinates[row["key"]])
        require(
            row["record"] == program["record"]
            and int(row["scene"]) == clip["scene"]
            and row["outcome"] == program["outcome"]
            and len(gaps) == program["steps"] == int(row["steps"])
            and (not gaps or (min(gaps) == 0) == (program["outcome"] == WIN)),
            "video trajectory",
        )
        tracks[role] = gaps
    require(
        grid["fps"] == 20
        and grid["frames"] == 1 + max(map(len, tracks.values())) + grid["end_hold"],
        "video command clock",
    )
    return tracks


def payload(d):
    base = d.HERE
    fixed = d is case
    summary = json.loads((base / "results/summary.json").read_bytes())
    data = summary["results"]
    tags = details.tags(base)
    videos = read(base / "videos/index.json")
    require(
        videos["receipt"] == summary["receipts"]["test"] and videos["examples"] == data["examples"],
        "example linkage",
    )
    scenes = read(base / "assessment.json")["data"]["scenes"]
    if fixed:
        sources = {case.SLOT: {k: k for k in case.ROLES}}
    else:
        sources = {
            g["slot"]: g["sources"] for g in read(base / "deployment.json")["data"]["assignments"]
        }
    programs, inputs = context(base)
    inputs = set(inputs).union(c["scene"] for c in videos["clips"])
    pictures = {}
    for frame in check.table(base / "results" / "frames.csv.xz"):
        s = int(frame["scene"])
        if s in inputs:
            path = d.ROOT / frame["panel"] / check.SIMULATOR / "starts" / f"{s}.bin"
            pictures[str(s)] = {"images": cameras(path, frame["sensor"]), "tag": tags[s]}
    require(set(pictures) == set(map(str, inputs)), "public frame coverage")
    distances = defaultdict(dict)
    episodes = {}
    for r in check.table(base / "approach/episodes.csv.xz"):
        episodes[int(r["slot"]), int(r["index"]), r["role"]] = r
        if r["nearest_mm"]:
            distances[int(r["slot"]), r["role"]][r["index"]] = float(r["nearest_mm"])
    coordinates = compressed(base / "approach/coordinates.json.xz")
    for clip in videos["clips"]:
        clip["gaps"] = movie_gaps(clip, episodes, coordinates)
    groups = []
    for slot, roles in details.assessed(base):
        groups.append(
            {
                "slot": slot,
                **programs[slot],
                "roles": {
                    k: series(seq, roles["parent"], sources[slot][k], distances[slot, k])
                    for k, seq in roles.items()
                },
            }
        )
    repeat = json.loads((base / "replication/summary.json").read_bytes())["stages"]
    return {
        "roles": list(case.ROLES if fixed else planning.LABELS),
        "groups": groups,
        "scenes": scenes,
        "tags": [tags.get(s) for s in scenes],
        "summary": data,
        "work": summary["work"],
        "videos": videos["clips"],
        "repeat": repeat,
        "pictures": pictures,
    }


def build(output=OUTPUT, *, verify=False):
    for d in STUDIES.values():
        check.verify(d.HERE)
        trajectory.verify(d.HERE)
    data = {name: payload(d) for name, d in STUDIES.items()}
    data["progress"] = details.verify()
    data["exposure"] = exposure.describe()
    html = standalone.page(VIEWER.read_text(), data)
    if verify:
        require(output.read_bytes() == html.encode(), "viewer reproduction")
    else:
        with output.open("x", encoding="utf-8") as file:
            file.write(html)
    return len(html.encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print("Viewer bytes", build(args.output, verify=args.verify))
