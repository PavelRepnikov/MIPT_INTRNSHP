"""Compare a single change to the warning against verified validation and deployment motion."""

import argparse
import hashlib
import json
import lzma
import multiprocessing as mp
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from evaluator import recording
from evaluator import simulator as sim
from report import diagnostics
from search import logs

from . import advance, capture, check, opportunity, protocol, repeat, tip_motion
from .check import require

HERE = check.HERE / "trajectory"
STAGES = ("opening", "hold", "vicinity", "command", "travel", "match")
_raw = None


def version():
    return logs.digest(
        [
            advance.version(),
            *[
                hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (HERE / "PLAN.md", Path(__file__), Path(tip_motion.__file__))
            ],
        ]
    )


def validation():
    plan = logs.read(protocol.LOCK)["plan"]
    cases = repeat.catalogue(protocol.ROOT, plan, "validation")
    require(
        len(cases) == 2020 and sum(len(c.paths) for c in cases.values()) == 4720, "validation set"
    )
    require(
        {c.scene for c in cases.values()} == set(plan["panels"][sim.PEG]["validation"])
        and len({c.policy for c in cases.values()}) == 101,
        "validation sources and layouts",
    )
    key = version()
    for case in cases.values():
        path = case.paths[0]
        record = logs.read(path)
        require(
            record["policy"] == case.policy and record["episode"]["seed"] == case.scene,
            "validation case",
        )
        yield logs.digest([key, record]), path, record


def prepare():
    global _raw
    _raw = sim.make_env(sim.PEG, False)


def execute(item):
    key, path, policy, out = item
    episode, meta = recording.read(path, expected_policy=policy)
    env = advance.Replay(_raw, protocol.ROOT / "validation" / sim.PEG, replay=True)
    start = time.monotonic()
    recording.replay(env, episode, meta)
    logs.write(
        out,
        {
            "key": key,
            "public": env.public.readings(),
            "reference": env.truth,
            "elapsed_s": time.monotonic() - start,
        },
    )


def collect(cache, workers):
    protocol.verify(runtime=True)
    cache.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        todo = []
        for key, path, r in validation():
            dest = cache / (key + ".json")
            if not dest.exists():
                todo.append((key, path, r["policy"], dest))
        print(len(todo), "validation recordings to replay", flush=True)
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=prepare
            ) as pool:
                for i, _ in enumerate(pool.map(execute, todo), 1):
                    if i % 128 == 0 or i == len(todo):
                        print(i, "of", len(todo), flush=True)


def recordings(folder, cache):
    with lzma.open(folder / "readings.jsonl.xz", "xt" if cache else "rt") as f:
        for key, _, r in validation():
            if cache:
                packet = logs.read(cache / (key + ".json"))
                f.write(json.dumps(packet, separators=(",", ":"), allow_nan=False) + "\n")
            else:
                packet = json.loads(f.readline())
            require(packet["key"] == key, "measurement identity")
            ep = r["episode"]
            yield (
                {"policy": r["policy"], "scene": str(ep["seed"]), "outcome": ep["outcome"]},
                packet,
                ep["actions"],
            )
        if not cache:
            require(not f.read(), "extra validation measurements")


def conditions(points, axis, radius, positions, actions):
    """An independent array calculation. Row i covers commands i through i+4."""
    near = (
        (points[:-5, 0] >= -10)
        & (points[:-5, 0] <= 20)
        & (np.max(np.abs(points[:-5, 1:]), axis=1) <= radius + 10)
    )
    pushes = (np.dot(actions, axis) >= 0.1).astype(int)
    effort = np.convolve(pushes, np.ones(5, dtype=int), mode="valid") >= 3
    travel = np.lib.stride_tricks.sliding_window_view(positions, 6).max(axis=1) - positions[:-5]
    return near, effort, travel <= 5


def windows(data, actions):
    """Check physical events independently. Explain which public condition fails first."""
    require(len(data["reference"]["tip"]) == len(actions) + 1, "actual tip trajectory")
    if len(actions) < 5:
        return set(), {}
    public, reference = data["public"], data["reference"]
    commands = np.array(actions)[:, :3]
    actual = np.array(reference["tip"])
    labels = conditions(actual, reference["axis"], reference["radius"], actual[:, 0], commands)
    events = set(np.flatnonzero(np.logical_and.reduce(labels)).tolist())
    if public["axis"] is None:
        return events, dict.fromkeys(range(len(actions) - 4), 0)
    frames = public["frames"]
    positions = np.array([v[0] for v in frames])
    points = np.array([v[2] or v[1] or [np.nan] * 3 for v in frames])
    measured = np.isfinite(points[:-5, 0])
    tests = conditions(points, public["axis"], public["radius"], positions, commands)
    levels = 1 + np.cumprod([measured, *tests], axis=0).sum(axis=0)
    return events, dict(enumerate(levels.tolist()))


def episode(original, packet, actions):
    tool, updated = tip_motion.excursions(packet["public"], actions)
    events, levels = windows(packet, actions)
    require(set(tool) == {i for i, v in levels.items() if v == 5}, "tool windows")
    result = {k: original[k] for k in ("policy", "scene", "outcome")}
    result.update(
        steps=len(actions),
        first_event=min(events, default=None),
        best_stage=STAGES[max(levels[i] for i in events)] if events else "absent",
    )
    for mode, flags in (("tool", tool), ("updated", updated)):
        first = min(flags, default=None)
        result[mode + "_start"] = first
        result[mode + "_match"] = int(first in events)
        result[mode + "_any"] = int(bool(events.intersection(flags)))
    result["travel_source"] = updated[min(updated)][0] if updated else "absent"
    return result


def summarize(rows):
    events = sum(r["best_stage"] != "absent" for r in rows)
    per_source = Counter()
    for r in rows:
        per_source[r["policy"]] += r["updated_match"] - r["tool_match"]
    out = {
        "n": len(rows),
        "physical": events,
        "commands": sum(r["steps"] for r in rows),
        "sources": len(per_source),
        "best_stage": dict(Counter(r["best_stage"] for r in rows)),
        "travel_source": dict(Counter(r["travel_source"] for r in rows)),
        "gained": sum(r["updated_match"] > r["tool_match"] for r in rows),
        "lost": sum(r["updated_match"] < r["tool_match"] for r in rows),
        "more": sum(v > 0 for v in per_source.values()),
        "same": sum(v == 0 for v in per_source.values()),
        "fewer": sum(v < 0 for v in per_source.values()),
    }
    for mode in ("tool", "updated"):
        flags = [r for r in rows if r[mode + "_start"] is not None]
        correct = sum(r[mode + "_match"] for r in rows)
        out[mode] = {
            "flags": len(flags),
            "correct": correct,
            "precision": correct / len(flags) if flags else None,
            "coverage": correct / events if events else None,
            "any": sum(r[mode + "_any"] for r in rows),
            "wins": sum(r["outcome"] == "success" for r in flags),
        }
    return out


def in_placement(indices, driver):
    return any(driver[i : i + 5] == [capture.PLACE] * 5 for i in indices)


def exposure():
    scenes = logs.read(protocol.LOCK)["plan"]["panels"][sim.PEG]["search"]
    _, parents = opportunity.panels(check.HERE)
    counts = {key: Counter() for key in parents}
    with lzma.open(opportunity.HERE / "readings.jsonl.xz", "rt") as f:
        for line, (key, job, anchor, _, _, record) in zip(
            f, opportunity.records(parents, scenes), strict=True
        ):
            data = json.loads(line)
            require(data["key"] == key, "anchor measurements")
            both = tip_motion.excursions(data["public"], record["episode"]["actions"])
            for name, flags in zip(("tool", "updated"), both, strict=True):
                counts[job, anchor][name] += int(in_placement(flags, record["driver"]))
    for r in check.read(opportunity.HERE / "results/requests.csv"):
        key = r["job"], int(r["anchor"])
        require(counts[key]["tool"] == int(r["editable"]), "reference warnings")
        yield {**{k: r[k] for k in ("job", "arm", "slot", "anchor", "first")}, **counts[key]}


def exposure_rates(rows):
    def describe(subset):
        return {
            "n": len(subset),
            **{name: sum(int(r[name]) > 0 for r in subset) for name in ("tool", "updated")},
            "groups": len({r["job"] for r in subset if int(r["updated"]) > 0}),
        }

    return {
        arm: {
            label: describe(
                [r for r in rows if r["arm"] == arm and (label == "all" or r["first"] == "True")]
            )
            for label in ("all", "first")
        }
        for arm in ("phase", "wrist")
    }


def check_baseline(rows, root):
    originals = (
        r for r in check.read(root / "progress/results/intervals.csv") if r["rule"] == "camera"
    )
    for r, s in zip(rows, originals, strict=True):
        require(
            r["policy"] == s["policy"]
            and r["scene"] == s["scene"]
            and r["first_event"] == check.optional(s["first_physical"])
            and r["tool_start"] == check.optional(s["first_start"])
            and r["tool_match"] == (s["first_result"] == "match")
            and r["tool_any"] == (s["any_match"] == "True"),
            "prior movement series",
        )


def export(folder, cache=None, *, out):
    if cache:
        folder.mkdir(parents=True)
    out.mkdir(parents=True)
    validation_rows = []
    digest = hashlib.sha256()
    elapsed = 0
    for original, packet, actions in recordings(folder, cache):
        digest.update(logs.digest(packet).encode())
        elapsed += packet["elapsed_s"]
        validation_rows.append(episode(original, packet, actions))
    dev = [episode(*t) for t in advance.evidence_packets(advance.HERE / "evidence", None)]
    check_baseline(dev, check.HERE)
    edits = list(exposure())
    result = {
        "version": version(),
        "validation_digest": digest.hexdigest(),
        "elapsed_s_sum": elapsed,
        "validation": summarize(validation_rows),
        "deployment": summarize(dev),
        "edits": exposure_rates(edits),
    }
    diagnostics._json(out / "summary.json", result)
    for name, rows in (("deployment", dev), ("validation", validation_rows), ("requests", edits)):
        diagnostics._csv(out / (name + ".csv"), rows)


def verify(folder):
    from report.release import same_directory

    with tempfile.TemporaryDirectory() as work:
        out = Path(work) / "tables"
        export(folder, out=out)
        same_directory(folder / "results", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    if args.replay:
        if args.out == HERE or args.out.exists():
            parser.error("Provide an unused output path")
        collect(args.replay, args.workers)
        export(args.out, args.replay, out=args.out / "results")
    verify(args.out)
    print("Verified 2,020 validation recordings, 9,984 deployment recordings and 153 requests.")


if __name__ == "__main__":
    main()
