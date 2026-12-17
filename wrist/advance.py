"""Replay archived deployment commands for a motion diagnostic, with no controller calls."""

import argparse
import hashlib
import itertools
import json
import lzma
import math
import multiprocessing as mp
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from report import diagnostics
from search import logs
from search.resets import MatchedStarts

from . import advance_scores as scores
from . import advance_signal as signal
from . import check, deploy, geometry, protocol
from .check import require

HERE = check.HERE / "progress"
ROOT = deploy.ROOT / "development"
PART = 13 * 128
_raw = None


def version():
    return logs.digest(
        {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (
                HERE / "PLAN.md",
                Path(signal.__file__),
                Path(scores.__file__),
                Path(__file__),
            )
        }
    )


class Replay(MatchedStarts):
    """Only allowlisted frames reach the public observer. Record truth separately."""

    def inspect(self, observation, info):
        self.public.observe(observation)
        point = sim.array(info["peg_head_pos_at_hole"])[0]
        x, y, z = [float(v) * 1000 for v in point]
        require(
            (x >= -15 and max(abs(y), abs(z)) <= self.truth["radius"])
            == bool(info["success"].item()),
            "native score",
        )
        self.truth["tip"].append([x + self.depth, y, z])

    def reset(self, **args):
        obs, info = super().reset(**args)
        self.public = signal.Observer()
        base = self.unwrapped
        self.depth = float(base.peg_half_sizes[0, 0].item()) * 1000
        axis = sim.array(base.box_hole_pose.to_transformation_matrix())[0, :3, 0]
        self.truth = {
            "axis": signal.vector(axis),
            "radius": float(base.box_hole_radii.item()) * 1000,
            "tip": [],
        }
        self.inspect(obs, info)
        return obs, info

    def step(self, action):
        result = self.env.step(action)
        self.inspect(sim.observe(result[0], False), result[-1])
        return result


def entries():
    plan = logs.read(deploy.PLAN)
    programs = {r["policy"]: r for r in plan["schedule"]}
    rows = check.read(deploy.HERE / "results/trials.csv")
    require(
        len(rows) == 9984
        and {(r["policy"], int(r["scene"])) for r in rows}
        == set(itertools.product(programs, plan["scenes"])),
        "full deployment panel",
    )
    for row in rows:
        job = programs[row["policy"]]
        path = ROOT / job["job"] / str(job["slot"]) / (row["scene"] + ".json")
        yield row, path


def prepare():
    global _raw
    _raw = sim.make_env(sim.PEG, False)


def execute(item):
    key, path, policy, output = item
    start = time.monotonic()
    episode, metadata = recording.read(path, expected_policy=policy)
    env = Replay(_raw, ROOT / sim.PEG, replay=True)
    recording.replay(env, episode, metadata)
    logs.write(
        output,
        {
            "key": key,
            "public": env.public.readings(),
            "reference": env.truth,
            "elapsed_s": time.monotonic() - start,
        },
    )


def packet(record, row, version_hash):
    require(
        record["policy"] == row["policy"]
        and record["episode"]["seed"] == int(row["scene"])
        and record["episode"]["outcome"] == row["outcome"]
        and logs.digest(record["episode"]["actions"]) == row["actions_sha256"],
        "deployment identity",
    )
    return logs.digest([version_hash, logs.digest(record)])


def collect(cache, workers):
    protocol.verify(runtime=True)
    deploy.verify()
    require(
        logs.read(ROOT / "seal.json")
        == json.loads((deploy.HERE / "results/summary.json").read_text())["usage"]["seal"],
        "deployment seal",
    )
    cache.mkdir(parents=True, exist_ok=True)
    version_hash = version()
    with logs.locked(cache):
        todo = []
        for row, path in entries():
            key = packet(logs.read(path), row, version_hash)
            output = cache / (key + ".json")
            if not output.exists():
                todo.append((key, path, row["policy"], output))
        print(len(todo), "action replays remaining", flush=True)
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=prepare
            ) as pool:
                for i, _ in enumerate(pool.map(execute, todo), 1):
                    if i % 128 == 0:
                        print("Verified", i, "of", len(todo), flush=True)


def assessment():
    traces = geometry.load(geometry.HERE)
    trials = {(r["job"], r["scene"]): r for r in check.read(check.HERE / "results/trials.csv")}
    for row in check.read(geometry.HERE / "results/episodes.csv"):
        key = row["job"], row["scene"]
        if row["stage"] != "assessment" or trials[key]["entered"] != "True":
            continue
        file = protocol.ROOT / "test" / row["job"] / (row["scene"] + ".json")
        record = logs.read(file)["episode"]
        trace = logs.digest(
            [record["actions"], record["state_hashes"], record["reset_sensor_hash"]]
        )
        require(trace == row["trace"], "assessment geometry")
        yield scores.entrance(row, record["milestones"]["entered"], traces[trace]["tip"])


def evidence_packets(folder, cache):
    cases = list(entries())
    parts = [folder / f"part-{i + 1:02}.jsonl.xz" for i in range(math.ceil(len(cases) / PART))]
    if cache is None:
        require(set(folder.iterdir()) == set(parts), "motion evidence parts")
    else:
        folder.mkdir(parents=True)
    version_hash = version()
    for part, stream in zip(parts, itertools.batched(cases, PART), strict=True):
        with lzma.open(part, "rt" if cache is None else "xt") as f:
            for row, path in stream:
                record = logs.read(path)
                key = packet(record, row, version_hash)
                if cache is None:
                    data = json.loads(f.readline())
                else:
                    data = logs.read(cache / (key + ".json"))
                    f.write(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")
                require(data["key"] == key, "motion evidence version")
                actions = record["episode"]["actions"]
                require(len(actions) == int(row["steps"]), "motion duration")
                yield row, data, actions
            if cache is None:
                require(f.read() == "", "extra motion packets")


def export(evidence, results, cache=None):
    rows = []
    digest = hashlib.sha256()
    commands = 0
    elapsed = 0
    for original, data, actions in evidence_packets(evidence, cache):
        digest.update(logs.digest(data).encode())
        commands += len(actions)
        elapsed += data["elapsed_s"]
        rows.extend(scores.compare(original, data["public"], data["reference"], actions))
    entries_seen = list(assessment())
    require(len(entries_seen) == 1313 and len(rows) == 9984 * len(signal.RULES), "episode count")
    result = {
        "version": version(),
        "digest": digest.hexdigest(),
        "assessment": scores.describe(entries_seen),
        "replayed": 9984,
        "commands": commands,
        "elapsed_s_sum": elapsed,
        "rules": {k: scores.summarize([r for r in rows if r["rule"] == k]) for k in signal.RULES},
    }
    results.mkdir(parents=True)
    diagnostics._csv(results / "entrances.csv", entries_seen)
    diagnostics._csv(results / "intervals.csv", rows)
    diagnostics._json(results / "summary.json", result)
    print(
        "Checked",
        result["replayed"],
        "recordings and",
        len(entries_seen),
        "original entrances",
        flush=True,
    )


def verify(directory=HERE):
    from report.release import same_directory

    with tempfile.TemporaryDirectory() as work:
        tables = Path(work) / "tables"
        export(directory / "evidence", tables)
        same_directory(directory / "results", tables)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replay", type=Path, help="Cache for a separate, resumable physical replay"
    )
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--workers", type=int, default=8, choices=range(1, 9))
    args = parser.parse_args()
    if args.replay:
        if args.out == HERE or args.out.exists():
            parser.error("Use an unused --out directory")
        collect(args.replay, args.workers)
        export(args.out / "evidence", args.out / "results", args.replay)
    verify(args.out)


if __name__ == "__main__":
    main()
