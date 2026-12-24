"""Deterministic side-by-side examples, fresh state-verified renders and synchronized telemetry."""

import argparse
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg

from discovery import closed_loop, design, evolution, movies, probes
from discovery.design import check
from evaluator import recording
from evaluator import simulator as sim
from evaluator.rollout import Episode
from experiments import records
from lessons import films as camera
from search import logs

from . import analysis, dataset, export, plan
from . import check as independent

OUT = plan.HERE / "movies"


def trial_key(t):
    return t["unit"], t["stage"], t["version"], t["index"]


def description(row):
    return {
        k: row[k]
        for k in (
            *analysis.BASE,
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
            "own",
        )
    }


def pair(kind, a, b):
    check(
        a
        and b
        and a["record"] != b["record"]
        and a["seed"] == b["seed"]
        and a["layout"] == b["layout"]
        and a["reset"] == b["reset"]
        and a["unit"] == b["unit"],
        "paired movie",
    )
    return {
        **analysis.info(a),
        "kind": kind,
        "stage": a["stage"],
        "index": a["index"],
        "seed": a["seed"],
        "clips": [description(a), description(b)],
    }


def informative(a, b):
    """Native solutions first, then visible regressions at late milestones, then a lift."""
    return (
        int(a["success"] != b["success"]),
        max(a["success"], b["success"]),
        int(a["ordered"] != b["ordered"]),
        int(a["after"] != b["after"]),
        int(a["next"] != b["next"]),
        int(a["lift"] != b["lift"]),
        max(a["next"], b["next"]),
        max(a["lift"], b["lift"]),
    )


def select(rows, choices):
    trials = {trial_key(r): r for r in rows}
    pairs = {k: [] for k in range(1, 6)}
    archive = []
    wins = {}
    for path in sorted(choices):
        selected = choices[path]
        for i in range(1, 129):

            def get(n, path=path, i=i):
                return trials.get((path, "test", n, i))

            a, b = (get(selected["new"][k]) for k in plan.ARMS)
            if a and b and a["steps"] and b["steps"] and a["record"] != b["record"]:
                item = pair("branches", a, b)
                pairs[a["case"]].append(
                    ((not (a["fault"] or b["fault"]), *informative(a, b)), item)
                )
                for t in (a, b):
                    if t["success"]:
                        wins.setdefault((t["task"], t["arm"]), item)
            c = get(selected["anchors"]["hold"])
            if b and c and b["record"] != c["record"] and b["steps"] and c["steps"]:
                archive.append((c, b))
    examples = [max(g, key=lambda p: p[0])[1] for g in pairs.values() if g]
    examples.extend(wins.values())
    for task in ("peg", "assembly"):
        for direction in ("gain", "loss"):
            for c, b in archive:
                if c["task"] != task or c["fault"] or b["fault"]:
                    continue
                left, right = (c, b) if direction == "gain" else (b, c)
                if (right["success"], right["next"], right["lift"]) > (
                    left["success"],
                    left["next"],
                    left["lift"],
                ):
                    examples.append(pair(direction, c, b))
                    break

    # Illustrative training examples, with no role in the test.
    for case, repeat, label, ref, index, kind in (
        (4, 1, "H.0", None, 1, "signal"),
        (2, 1, "C.0", "G.0", 3, "error"),
        (3, 2, "F.0", "F.1", 3, "angle"),
        (5, 1, "C.0", "C.1", 6, "timing"),
    ):
        path = plan.name(case, repeat)
        if ref is None:
            row = next((x for x in rows if x["unit"] == path and x["version"] == label), None)
            if not row:
                continue
            ref = row["recommended"]
        a, b = (trials.get((path, "fork", k, index)) for k in (label, ref))
        if a and b and a["steps"] and b["steps"]:
            examples.append(pair(kind, a, b))
    # The same public recommendation led to G and H. On this selection layout
    # their parent lifted the cap, while both edits lost the initial placement.
    path = plan.name(3, 2)
    parent = trials.get((path, "validation", "E.0", 11))
    for label in ("G.0", "H.0"):
        edited = trials.get((path, "validation", label, 11))
        if parent and edited and edited["recommended"] == "E.0":
            examples.append(pair("placement", parent, edited))
    done = {}
    for group in examples:
        ids = tuple(c["record"] for c in group["clips"])
        done.setdefault(ids, group)
    return list(done.values())


def schedule():
    independent.verify()
    choices = logs.read(plan.RECEIPTS / "choices.json")["choices"]
    rows = [analysis.events(t) for t in analysis.table(export.OUT, "trials")]
    links = {(t["unit"], t["name"]): t["recommended"] for t in analysis.table(export.OUT, "calls")}
    for r in rows:
        r["recommended"] = links.get((r["unit"], r["version"][0]))
    return select(rows, choices)


def clips(groups):
    unique = {}
    for g in groups:
        for c in g["clips"]:
            unique.setdefault(c["record"], c)
    return list(unique.values())


def projection(result, case):
    view = camera.view(result, case)
    view["name"] = f"c{case['case']}-" + view["name"]
    return view


def render(root, env, folder, case):
    base = root / case["unit"]
    item = closed_loop.original(base, case)
    observed = projection(item, case)
    path = folder / (observed["name"] + ".mp4")
    rows = dataset.read(root, case["unit"], case, "fork")["data"]["rows"]
    source = evolution.materialize(rows)[case["version"]]
    episode = Episode(**item["episode"])
    with probes.worker(episode.task, source + movies.OBSERVE) as observer:
        panel = movies.Instrumented(env, base / "frames" / case["task"], observer)
        recording.replay(panel, episode, item["simulator"], path)
        usage = movies.measurements(observer.finish(episode.actions))
    png = path.with_suffix(".png")
    png.write_bytes(camera.poster(path, observed["still"]))
    print(path.name, observed["steps"], flush=True)
    return {
        **observed,
        "camera": usage,
        "sha256": records.file_hash(path),
        "still_sha256": records.file_hash(png),
    }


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
        check(item["camera"]["status"] in {"matched", "unavailable", "diverged"}, "camera probe")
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
