"""Record paired, first-in-order examples only after closing the test set."""

import argparse
import hashlib
import subprocess
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg

from discovery import closed_loop, design, sensors
from discovery.design import check
from evaluator import recording, simulator
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts

from . import check as independent
from . import journal, plan, publish

OUT = plan.HERE / "movies"


def rows():
    return [
        {**r, **{k: int(r[k]) for k in ("repeat", "index", "seed", "steps")}}
        for r in independent.table(publish.OUT / "trials.csv")
    ]


def info(row):
    return {
        k: row[k]
        for k in (
            "repeat",
            "task",
            "stage",
            "arm",
            "version",
            "index",
            "seed",
            "steps",
            "outcome",
            "policy",
            "record",
        )
    }


def choose(trials, calls, comparisons):
    """Samples for inspection. No program evaluations are selected by visual appeal."""
    groups = []
    usable = [t for t in trials if t["record"] and t["outcome"] not in sensors.FAULTS]
    # The first full training success in the actual proposal order and the first
    # nonfault miss of that very version. The scenes in this pair are different.
    order = {(int(r["repeat"]), r["name"]): int(r["slot"]) for r in calls}
    train = sorted(
        [t for t in usable if t["stage"] in ("prefix", "fork")],
        key=lambda x: (order[x["repeat"], x["version"].split(".")[0]], x["version"], x["index"]),
    )
    first = next((x for x in train if x["outcome"] == "success"), None)
    if first:
        miss = next(
            (
                x
                for x in train
                if x["version"] == first["version"]
                and x["repeat"] == first["repeat"]
                and x["outcome"] != "success"
            ),
            None,
        )
        groups.append(
            {
                "kind": "training",
                "task": first["task"],
                "clips": [info(t) for t in (first, miss) if t],
            }
        )

    # The first clean same-scene contrast with changed actions and the first
    # silent one, if either exists. No extra training or validation queries.
    paired = {(int(c["repeat"]), c["id"]) for c in comparisons if c["status"] == "paired"}
    available = {(t["repeat"], t["version"], t["index"]): t for t in train}
    for mode in ("changed", "same"):
        for t in train:
            family, v = t["version"].split(".")
            if v != "1" or (t["repeat"], family) not in paired or t["v1_difference"] != mode:
                continue
            other = available.get((t["repeat"], family + ".0", t["index"]))
            if other:
                groups.append(
                    {"kind": "switch_" + mode, "task": t["task"], "clips": [info(other), info(t)]}
                )
                break

    for task in plan.SPEC.tasks:
        panel = {
            (x["repeat"], x["index"], x["arm"]): x
            for x in usable
            if x["task"] == task and x["stage"] == "test"
        }
        options = {}
        for repeat in journal.REPEATS:
            for index in range(plan.SPEC.test):
                a, b = (panel.get((repeat, index, arm)) for arm in plan.SPEC.arms)
                if not a or not b:
                    continue
                check(a["seed"] == b["seed"], "one held-out scene")
                key = (a["outcome"] == "success", b["outcome"] == "success")
                name = {
                    (True, False): "report_win",
                    (False, True): "lesson_win",
                    (True, True): "both",
                    (False, False): "neither",
                }[key]
                options.setdefault(name, [info(a), info(b)])
        kinds = [n for n in ("lesson_win", "report_win") if n in options]
        if not kinds:
            kinds = [n for n in ("both", "neither") if n in options]
        for kind in kinds:
            groups.append({"kind": kind, "task": task, "clips": options[kind]})
    return groups


def schedule():
    independent.verify()
    return choose(
        rows(),
        independent.table(publish.OUT / "calls.csv"),
        independent.table(publish.OUT / "transfer.csv"),
    )


def filename(case):
    return f"{case['stage']}-{case['repeat']}-{case['version']}-{case['index']:03d}"


def poster(path, tick):
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-nostdin",
        "-threads",
        "1",
        "-i",
        str(path),
        "-vf",
        f"select=eq(n\\,{tick})",
        "-frames:v",
        "1",
        "-codec:v",
        "png",
        "-threads",
        "1",
        "-f",
        "image2pipe",
        "pipe:1",
    ]
    data = subprocess.run(cmd, check=True, stdout=subprocess.PIPE).stdout
    check(data.startswith(b"\x89PNG"), "decoded original movie still")
    return data


def clips(groups):
    unique = {}
    for group in groups:
        for case in group["clips"]:
            unique.setdefault(case["record"], case)
    return list(unique.values())


def record(root, case):
    return closed_loop.original(journal.folder(root, case["repeat"]), case)


def view(result, case):
    ep = result["episode"]
    check(len(result["hand"]) == case["steps"] + 1, "synchronized public telemetry")
    check(
        len(ep["actions"]) == case["steps"]
        and all(len(a) == 7 and all(-1 <= v <= 1 for v in a) for a in ep["actions"]),
        "one bounded action per frame except the last",
    )
    events = ep["milestones"]
    tick = min(case["steps"], max(events.values(), default=case["steps"] // 2))
    if result["success"]:
        tick = case["steps"]
    return {
        "record": case["record"],
        "name": filename(case),
        "hz": result["simulator"]["control_hz"],
        "steps": case["steps"],
        "still": tick,
        "milestones": events,
        "hand": result["hand"],
        "actions": ep["actions"],
    }


def create(root, dest, groups, *, receipt=journal.receipt, tasks=plan.SPEC.tasks):
    check(not dest.exists() and not dest.is_symlink(), "unused movie folder")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "movies"
        folder.mkdir()
        entries = []
        for task in tasks:
            cases = [c for c in clips(groups) if c["task"] == task]
            if not cases:
                continue
            env = simulator.make_env(design.TASKS[task], False)
            try:
                for case in cases:
                    result = record(root, case)
                    item = view(result, case)
                    stem = item["name"]
                    movie = folder / (stem + ".mp4")
                    base = journal.folder(root, case["repeat"])
                    recording.replay(
                        MatchedStarts(env, base / "frames" / task, replay=True),
                        Episode(**result["episode"]),
                        result["simulator"],
                        movie,
                    )
                    png = poster(movie, item["still"])
                    (folder / (stem + ".png")).write_bytes(png)
                    entries.append(
                        {
                            **item,
                            "sha256": hashlib.sha256(movie.read_bytes()).hexdigest(),
                            "still_sha256": hashlib.sha256(png).hexdigest(),
                        }
                    )
                    print(stem, case["steps"], case["outcome"], flush=True)
            finally:
                env.close()
        logs.write(
            folder / "index.json",
            {
                "test": receipt(root),
                "groups": groups,
                "movies": entries,
                "elapsed_s": time.monotonic() - start,
            },
        )
        folder.rename(dest)


def verify(root, dest, groups, *, receipt=journal.receipt):
    data = logs.read(dest / "index.json")
    check(
        data["groups"] == groups and data["test"] == receipt(root),
        "first-in-order examples",
    )
    items = {x["record"]: x for x in data["movies"]}
    check(len(data["movies"]) == len(items) == len(clips(groups)), "one film per episode")
    expected = {"index.json"}
    for case in clips(groups):
        k = case["record"]
        item = items[k]
        source = view(record(root, case), case)
        check({field: item[field] for field in source} == source, "film and measurements")
        stem = item["name"]
        mp4 = dest / (stem + ".mp4")
        png = dest / (stem + ".png")
        expected.update((mp4.name, png.name))
        check(hashlib.sha256(mp4.read_bytes()).hexdigest() == item["sha256"], "movie bytes")
        check(hashlib.sha256(png.read_bytes()).hexdigest() == item["still_sha256"], "still bytes")
        frames, _ = imageio_ffmpeg.count_frames_and_secs(str(mp4))
        check(frames == case["steps"] + 1, "reset and every command")
        check(poster(mp4, item["still"]) == png.read_bytes(), "selected frame")
    check(expected == {p.name for p in dest.iterdir()}, "all films")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--make", action="store_true")
    args = parser.parse_args()
    groups = schedule()
    if args.make:
        create(args.root, args.output, groups)
    data = verify(args.root, args.output, groups)
    print(
        len(groups),
        "examples",
        len(data["movies"]),
        "recordings",
        sum(m["steps"] for m in data["movies"]),
        "replayed actions",
    )


if __name__ == "__main__":
    main()
