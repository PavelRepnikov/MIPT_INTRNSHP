"""Deterministic pairs for inspecting sealed examples with matched starts."""

import argparse
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg

from discovery import closed_loop, design
from discovery.design import check
from evaluator import recording
from evaluator import simulator as sim
from evaluator.rollout import Episode
from experiments import records
from lessons import films as camera
from retention.films import clips, informative, trial_key
from retention.films import projection as basic
from search import logs
from search.resets import MatchedStarts

from . import analysis, dataset, export, plan
from . import check as independent

OUT = plan.HERE / "movies"


def valid(a, b):
    if not (a and b and a["steps"] and b["steps"] and a["record"] != b["record"]):
        return False
    check(
        all(a[k] == b[k] for k in ("unit", "stage", "seed", "index", "layout", "reset")),
        "same scene and observation",
    )
    return True


# Post-hoc illustrations on the training and validation panels. They are never used
# to choose a program or estimate a rate. Indices below are one-based.
ILLUSTRATIONS = (
    ("reach", "fork", 6, 3, "C.0", "G.0"),
    ("aperture", "fork", 7, 3, "D.0", "F.0"),
    ("estimate", "fork", 2, 4, "C.0", "C.1"),
    ("sustained", "validation", 7, 7, "D.0", "F.0"),
    ("refit_reverse", "validation", 1, 10, "C.0", "C.2"),
    ("refit_forward", "validation", 1, 11, "C.0", "C.2"),
)


def select(rows, choices, exposures, illustrations=()):
    """Select one illustrative pair per search and preserve first examples separately."""
    trials = {trial_key(r): r for r in rows}
    pairs = {}

    def add(kind, a, b):
        if not valid(a, b):
            return
        keys = tuple(sorted((a["record"], b["record"])))
        if keys in pairs:
            if kind not in pairs[keys]["reasons"]:
                pairs[keys]["reasons"].append(kind)
            return
        fields = (
            *analysis.SCOPE,
            "version",
            "arm",
            "seed",
            "index",
            "record",
            "stage",
            "policy",
            "steps",
            "outcome",
            "success",
            "H",
            "lift",
            "next",
            "after",
            "ordered",
            "run",
            "witness",
            "effect",
            "run_at",
            "effect_at",
        )
        pairs[keys] = {
            **{k: a[k] for k in (*analysis.SCOPE, "stage", "index", "seed")},
            "reasons": [kind],
            "clips": [{k: t[k] for k in fields} for t in (a, b)],
        }

    first = set()
    wins = set()
    for path in sorted(choices):
        options = []
        for i in range(1, plan.SIZES["test"] + 1):
            a, b = (trials.get((path, "test", choices[path]["new"][k], i)) for k in plan.ARMS)
            if not valid(a, b):
                continue
            if a["task"] not in first:
                add("first", a, b)
                first.add(a["task"])
            for t in (a, b):
                if t["success"] and (t["task"], t["arm"]) not in wins:
                    add("success", a, b)
                    wins.add((t["task"], t["arm"]))
            options.append((a, b))
        if options:
            best = max(
                options,
                key=lambda pair: (
                    not any(t["fault"] for t in pair),
                    *informative(*pair),
                    pair[0]["effect"] != pair[1]["effect"],
                ),
            )
            add("branches", *best)
    delivered = set()
    for e in exposures:
        if e["kind"] != "parent" or e["seen"] != "1" or e["group"] != "different_next":
            continue
        if e["task"] in delivered:
            continue
        left, right = (trials[e["unit"], "fork", e[k], int(e["index"])] for k in ("left", "right"))
        add("delivered", left, right)
        delivered.add(e["task"])
    # Show self-reports that agree or disagree with a physical advance, even with no wins.
    examples = set()
    for t in rows:
        if t["arm"] == "anchor" or not t["steps"]:
            continue
        candidates = []
        if t["success"]:
            candidates.append("native_" + t["stage"])
        if t["stage"] == "fork" and t["effect"] == 1:
            candidates.append("witness" if t["next"] else "witness_only")
        for kind in candidates:
            if (t["task"], kind) in examples:
                continue
            peers = (
                [t["base"]]
                if t["stage"] == "fork"
                else [f"{t['version'][0]}.{j}" for j in range(3)]
                if t["stage"] == "validation"
                else ["B.0", *choices[t["unit"]]["new"].values()]
            )
            others = [trials.get((t["unit"], t["stage"], peer, t["index"])) for peer in peers]
            if other := next((x for x in others if valid(t, x)), None):
                add(kind, other, t)
                examples.add((t["task"], kind))
    for kind, stage, case, i, one, two in illustrations:
        check(stage in ("fork", "validation"), "illustrations only on development panels")
        (unit,) = {t["unit"] for t in rows if t["case"] == case}
        a, b = (trials[unit, stage, k, i] for k in (one, two))
        check(valid(a, b), "paired illustration")
        add(kind, a, b)
    check(pairs, "paired examples")
    return list(pairs.values())


def schedule():
    independent.verify()
    choices = logs.read(plan.RECEIPTS / "choices.json")["choices"]
    rows = [analysis.events(t) for t in analysis.table(export.OUT, "trials")]
    links = {(t["unit"], t["name"]): t["base"] for t in analysis.table(export.OUT, "calls")}
    for r in rows:
        r["base"] = links.get((r["unit"], r["version"][0]))
    return select(rows, choices, independent.table(export.OUT / "exposure.csv"), ILLUSTRATIONS)


def projection(item, case):
    view = basic(item, case)
    changes = []
    if case["arm"] != "anchor" and (notes := item["notes"]) and notes["status"] == "matched":
        for t, tag, r, e, *_ in notes["events"]:
            if tag == 255:
                changes.append([t, r, e])
    return {**view, "declared": changes}


def render(root, env, folder, case):
    base = root / case["unit"]
    item = closed_loop.original(base, case)
    observed = projection(item, case)
    path = folder / (observed["name"] + ".mp4")
    recording.replay(
        MatchedStarts(env, base / "frames" / case["task"], replay=True),
        Episode(**item["episode"]),
        item["simulator"],
        path,
    )
    png = path.with_suffix(".png")
    png.write_bytes(camera.poster(path, observed["still"]))
    print(path.name, observed["steps"], flush=True)
    return {**observed, "sha256": records.file_hash(path), "still_sha256": records.file_hash(png)}


def verify(root, dest=OUT):
    manifest = logs.read(dest / "manifest.json")
    groups = schedule()
    check(manifest["result"] == dataset.chain(root) and manifest["pairs"] == groups, "movie sample")
    index = {c["record"]: c for c in manifest["items"]}
    expected = {"manifest.json"}
    check(len(index) == len(manifest["items"]) == len(clips(groups)), "unique clips")
    for clip in clips(groups):
        item = index[clip["record"]]
        view = projection(closed_loop.original(root / clip["unit"], clip), clip)
        check({k: item[k] for k in view} == view, "same telemetry")
        path = dest / (item["name"] + ".mp4")
        png = path.with_suffix(".png")
        expected.update((path.name, png.name))
        check(
            records.file_hash(path) == item["sha256"]
            and records.file_hash(png) == item["still_sha256"],
            "video and still",
        )
        check(
            imageio_ffmpeg.count_frames_and_secs(str(path))[0] == clip["steps"] + 1,
            "full trajectory",
        )
        check(camera.poster(path, view["still"]) == png.read_bytes(), "same decoded frame")
    check(expected == {p.name for p in dest.iterdir()}, "only selected movies")
    return manifest


def create(root, dest=OUT):
    check(not dest.exists() and not dest.is_symlink(), "unused movie folder")
    groups = schedule()
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "movies"
        folder.mkdir()
        entries = []
        for task in ("peg", "assembly"):
            group = [c for c in clips(groups) if c["task"] == task]
            if not group:
                continue
            env = sim.make_env(design.TASKS[task], False)
            try:
                for c in group:
                    entries.append(render(root, env, folder, c))
            finally:
                env.close()
        logs.write(
            folder / "manifest.json",
            {
                "pairs": groups,
                "result": dataset.chain(root),
                "items": entries,
                "seconds": time.monotonic() - start,
            },
        )
        data = verify(root, folder)
        folder.rename(dest)
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--dest", type=Path, default=OUT)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    item = (create if args.render else verify)(args.root, args.dest)
    print(len(item["pairs"]), "pairs", len(item["items"]), "films", round(item["seconds"], 1), "s")


if __name__ == "__main__":
    main()
