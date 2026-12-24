"""Replay recorded placement edits. There is no model request or policy evaluation."""

import argparse
import hashlib
import json
import lzma
import multiprocessing as mp
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from report import diagnostics
from search import logs
from wrist import advance, advance_scores, advance_signal, tip_motion, tip_note

from . import placement, protocol, recount
from .recount import require

HERE = protocol.HERE / "motion"
SEARCH = protocol.ROOT / "search"
FILE = "readings.jsonl.xz"
_raw = None


def version():
    fixed = [protocol.HERE / "FOLLOWUP.md", protocol.LOCK, protocol.HERE / "results/files.json"]
    modules = (advance, advance_signal, advance_scores, tip_motion, tip_note, placement)
    fixed.extend(Path(m.__file__) for m in modules)
    fixed.append(Path(__file__))
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in fixed}


def path(e):
    return logs.folder(SEARCH / e["job"], int(e["slot"])) / (e["scene"] + ".json")


def recordings(episodes):
    for group in episodes.values():
        for e in group:
            if e["commands"]:
                yield e


def initialize():
    global _raw
    _raw = sim.make_env(sim.PEG, False)


def execute(item):
    e, dest = item
    start = time.monotonic()
    p = path(e)
    r = logs.read(p)
    require(logs.digest(r) == e["record"], "original replay identity")
    episode, metadata = recording.read(p, expected_policy=e["policy"])
    env = advance.Replay(_raw, SEARCH / sim.PEG, replay=True)
    recording.replay(env, episode, metadata)
    logs.write(
        dest,
        {
            "record": e["record"],
            "actions": episode.actions,
            "driver": r["driver"],
            "public": env.public.readings(),
            "reference": env.truth,
            "elapsed_s": time.monotonic() - start,
        },
    )


def collect(cache, workers):
    protocol.verify(runtime=True)
    require((protocol.ROOT / "test/seal.json").exists(), "sealed assessment")
    flat, _, _ = recount.load(protocol.HERE / "results")
    _, _, episodes = placement.census(flat)
    cache.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        source = cache / "source.json"
        if not source.exists():
            require(not any(p.name != ".lock" for p in cache.iterdir()), "fresh cache")
            logs.write(source, version())
        require(logs.read(source) == version(), "replay version")
        paths = [(e, cache / f"{e['record']}.json") for e in recordings(episodes)]
        todo = [(e, p) for e, p in paths if not p.exists()]
        print(len(todo), "of", len(paths), "placement traces to replay", flush=True)
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=initialize
            ) as pool:
                for i, _ in enumerate(pool.map(execute, todo), 1):
                    if i % 64 == 0 or i == len(todo):
                        print(i, "of", len(todo), flush=True)


def packets(folder, traces, cache):
    if cache:
        require(logs.read(cache / "source.json") == version(), "matching observer")
        with lzma.open(folder / FILE, "xt", preset=3) as stream:
            for e in traces:
                packet = logs.read(cache / f"{e['record']}.json")
                stream.write(json.dumps(packet, separators=(",", ":"), allow_nan=False) + "\n")
                yield e, packet
    else:
        with lzma.open(folder / FILE, "rt") as stream:
            for e, line in zip(traces, stream, strict=True):
                yield e, json.loads(line)


def derive(flat, folder, *, journals=False, cache=None):
    requests, parents, episodes = placement.census(flat)
    readings, signals, actions, raw = {}, {}, {}, {}
    samples, comparisons, edits = [], [], []
    seconds = 0.0
    for e, data in packets(folder, recordings(episodes), cache):
        key = e["record"]
        require(key not in signals, "unique recording")
        if journals:
            r = logs.read(path(e))
            require(
                logs.digest(r) == key
                and r["driver"] == data["driver"]
                and r["episode"]["actions"] == data["actions"],
                "phase and action identity",
            )
            raw[key] = r
        row, notes = placement.sample(e, data, placement.position(e, "slot") in parents)
        signals[key], readings[key], actions[key] = row, notes, data["actions"]
        samples.append(row)
        seconds += data["elapsed_s"]
    limit = logs.read(protocol.LOCK)["max_body_bytes"]
    for r in requests:
        a, b = (episodes[placement.position(r, k)] for k in ("anchor", "slot"))
        cases = [
            placement.paired(r, x, y, signals, actions, raw) for x, y in zip(a, b, strict=True)
        ]
        copy = logs.read(path(b[0]).parent / "request.json") if journals else None
        notes = [readings[e["record"]] for e in a]
        edits.append(placement.proposal(r, cases, notes, limit, copy))
        comparisons.extend(cases)
    stats = placement.summarize(samples, edits, comparisons)
    stats["worker_s"] = seconds
    stats["version"] = version()
    stats["evidence_sha256"] = hashlib.sha256((folder / FILE).read_bytes()).hexdigest()
    return {"samples": samples, "pairs": comparisons, "requests": edits}, stats


def tables(folder, data, stats):
    for key, rows in data.items():
        diagnostics._csv(folder / f"{key}.csv", rows)
    diagnostics._json(folder / "summary.json", stats)


def save(cache, dest):
    require(not dest.exists(), "new evidence directory")
    flat, _, _ = recount.load(protocol.HERE / "results")
    with logs.locked(cache), tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        output = Path(temp) / "evidence"
        output.mkdir()
        data, stats = derive(flat, output, journals=True, cache=cache)
        tables(output, data, stats)
        output.rename(dest)


def verify(flat, folder=HERE, *, journals=False):
    data, stats = derive(flat, folder, journals=journals)
    with tempfile.TemporaryDirectory() as work:
        new = Path(work)
        tables(new, data, stats)
        require(
            {p.name for p in folder.iterdir()} == {FILE, *(p.name for p in new.iterdir())},
            "motion evidence files",
        )
        for p in new.iterdir():
            require(p.read_bytes() == (folder / p.name).read_bytes(), "motion table " + p.name)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    commands = parser.add_subparsers(dest="action", required=True)
    command = commands.add_parser("collect")
    command.add_argument("cache", type=Path)
    command.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    commands.add_parser("save").add_argument("cache", type=Path)
    commands.add_parser("verify").add_argument("--journals", action="store_true")
    args = parser.parse_args()
    if args.action == "verify":
        stats = verify(recount.load(protocol.HERE / "results")[0], args.out, journals=args.journals)
        print(stats["replayed"], "verified recordings")
        return
    require(
        not any(
            p.resolve().is_relative_to(protocol.ROOT.resolve()) for p in (args.cache, args.out)
        ),
        "separate motion directory",
    )
    if args.action == "collect":
        collect(args.cache, args.workers)
    else:
        save(args.cache, args.out)


if __name__ == "__main__":
    main()
