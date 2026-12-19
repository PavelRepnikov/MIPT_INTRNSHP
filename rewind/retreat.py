"""Change only movement 22's initial axial target. Never alter the registered menu."""

import argparse
import csv
import io
import json
import lzma
import multiprocessing as mp
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from statistics import median

from evaluator import sandbox
from evaluator import simulator as sim
from report.approach import gap_mm
from search import logs
from study import register

from . import deploy, engine, motion, run, scoring
from . import design as d

DEST = d.HERE / "retreat"
PLAN = d.HERE / "RETREAT.md"
ARCHIVE = "episodes.json.xz"
_env = _root = _programs = None


def zero_shift(chosen):
    move = motion.menu()[chosen]
    d.require(chosen == 22 and move.ticks == 6 and move.shift == -34.25728, "retreat target")
    return replace(move, shift=0.0)


def setup(root, *, history):
    if history:
        register.git(
            "merge-base",
            "--is-ancestor",
            register.publication(PLAN),
            register.publication(d.FINAL) + "^",
        )
    screen, _ = run.verify_stage(root, "screen", history=history)
    search, _ = run.verify_stage(root, "search", history=history)
    assessment, rows = run.verify_stage(root, "assessment", history=history)
    chosen = search["data"]["selected"]
    neutral = zero_shift(chosen)
    base = screen["data"]
    parents = logs.read(d.LOCK)["plan"]["parents"]
    programs = {
        p: deploy.compile_candidate(parents[p - 1], neutral)
        for p in base["parents"] + base["unseen"]
    }
    binding = {
        "assessment": logs.digest(assessment),
        "chosen": chosen,
        "change": asdict(neutral),
        "inputs": {
            name: sha256((d.HERE / name).read_bytes()).hexdigest()
            for name in (PLAN.name, "retreat.py", "deploy.py")
        },
        "programs": {str(p): sandbox.identifier(b) for p, b in programs.items()},
    }
    columns = ("parent", "scene", "trigger", "selected")
    cases = [
        {"group": "development", **{k: row[k] for k in columns}} for row in search["data"]["cases"]
    ]
    cases.extend(scoring.paired(rows, base["parents"], chosen))
    return binding, programs, cases


def init(root, programs):
    global _env, _root, _programs
    _env = sim.make_env(sim.PEG, False)
    _root = root
    _programs = programs


def execute(job):
    stage, parent, scene = job
    env = engine.Instrument(_env, _root / stage, replay=True)
    episode = sandbox.run_candidate(env, _programs[parent], seed=scene)
    return {"start": list(job), "result": env.packet(episode)}


def key(case):
    stage = "screen" if case["group"] == "development" else "assessment"
    return stage, case["parent"], case["scene"]


def advance(record, trigger):
    """Signed tip displacement in the evaluator's frame, after up to six commands."""
    x = record["tip"]
    last = min(len(x), trigger + 6)
    d.require(last >= trigger > 0, "observed warning")
    return 1000 * (x[last - 1][0] - x[trigger - 1][0]), last - trigger


def evaluate(root, chosen, case, packet):
    stage, p, scene = key(case)
    d.require(packet["start"] == [stage, p, scene], "matched intervention")
    original = logs.read(run.raw(root, stage, p, scene, scoring.BASE))["result"]
    ref_stage = "search" if stage == "screen" else "assessment"
    full = logs.read(run.raw(root, ref_stage, p, scene, chosen))["result"]
    result = packet["result"]
    t = case["trigger"]
    d.require(original["end"] == t, "intervention time")
    engine.match(original, result, t)
    ep = result["episode"]
    steps = len(ep["actions"])
    d.require(
        len(result["tip"]) == steps <= 100 and len(ep["state_hashes"]) == steps + 1, "horizon"
    )
    if ep["outcome"] == "truncated":
        d.require(steps == 100 and ep["truncated"], "timeout")
    win = int(ep["outcome"] == "success")
    reached = [i for i, x in enumerate(result["tip"], 1) if gap_mm(x, result["radius"]) == 0]
    d.require(reached == ([steps] if win else []), "native outcome")
    d.require((full["episode"]["outcome"] == "success") == case["selected"], "reference win")
    x, n = advance(full, t)
    y, m = advance(result, t)
    return {
        "zero_shift": win,
        "outcome": ep["outcome"],
        "steps": steps,
        "selected_axial_mm": x,
        "zero_shift_axial_mm": y,
        "selected_ticks": n,
        "zero_shift_ticks": m,
        "rounded_channels": result["capture"]["rounded_channels"],
    }


def measurements(root, chosen, cases, packets):
    remaining = iter(packets)
    absent = object()
    rows = []
    for case in cases:
        row = {k: case[k] for k in ("group", "parent", "scene", "trigger", "selected")}
        if case["trigger"] is None:
            d.require(case["selected"] == case["original"], "unchanged start")
            row["zero_shift"] = case["original"]
        else:
            packet = next(remaining, absent)
            d.require(packet is not absent, "missing trial")
            row.update(evaluate(root, chosen, case, packet))
        rows.append(row)
    d.require(next(remaining, absent) is absent, "extra trial")
    return rows


def summary(rows):
    executed = [r for r in rows if r["trigger"] is not None]
    result = {
        "executions": len(executed),
        "commands": sum(r["steps"] for r in executed),
        "outcomes": dict(Counter(r["outcome"] for r in executed)),
        "rounded_resets": sum(r["rounded_channels"] > 0 for r in executed),
    }
    for group in ("development", "seen", "new"):
        panel = [r for r in rows if r["group"] == group]
        alerts = [r for r in panel if r["trigger"] is not None]
        stats = scoring.compare(panel, "selected", "zero_shift")
        if group == "development":
            del stats["layout_interval_pp"]
        stats.update(
            starts=len(panel), warnings=len(alerts), zero_wins=sum(r["zero_shift"] for r in panel)
        )
        for name in ("selected", "zero_shift"):
            values = [r[f"{name}_axial_mm"] for r in alerts]
            stats[f"{name}_median_axial_mm"] = median(values) if values else None
            stats[f"{name}_short"] = sum(r[f"{name}_ticks"] < 6 for r in alerts)
        result[group] = stats
    return result


def table(rows):
    buf = io.StringIO(newline="")
    fields = list(dict.fromkeys(k for r in rows for k in r))
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def collect(root, dest, workers):
    d.require(not dest.exists() and not dest.is_symlink(), "new comparison directory")
    d.verify(runtime=True)
    binding, programs, cases = setup(root, history=True)
    jobs = [key(c) for c in cases if c["trigger"] is not None]
    packets = []
    start = time.monotonic()
    with ProcessPoolExecutor(
        workers, mp_context=mp.get_context("spawn"), initializer=init, initargs=(root, programs)
    ) as pool:
        for i, packet in enumerate(pool.map(execute, jobs), 1):
            packets.append(packet)
            if i % 25 == 0 or i == len(jobs):
                print(f"Zero shift · {i}/{len(jobs)}", flush=True)
    elapsed = time.monotonic() - start
    rows = measurements(root, binding["chosen"], cases, packets)
    result = summary(rows)
    data = lzma.compress(
        json.dumps(packets, separators=(",", ":"), allow_nan=False).encode(), preset=4
    )
    receipt = {
        "binding": binding,
        "workers": workers,
        "seconds": elapsed,
        "episodes_sha256": sha256(data).hexdigest(),
        "summary": result,
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "retreat"
        folder.mkdir()
        (folder / ARCHIVE).write_bytes(data)
        (folder / "paired.csv").write_bytes(table(rows))
        logs.write(folder / "summary.json", receipt)
        d.require(not dest.exists(), "comparison already published")
        folder.rename(dest)
    return result


def audit(root, dest, *, history=True):
    binding, _, cases = setup(root, history=history)
    saved = logs.read(dest / "summary.json")
    d.require(saved["binding"] == binding, "method and assessment")
    data = (dest / ARCHIVE).read_bytes()
    d.require(sha256(data).hexdigest() == saved["episodes_sha256"], "trial digest")
    with lzma.open(io.BytesIO(data)) as stream:
        limit = 80 * 1024 * 1024
        raw = stream.read(limit + 1)
        d.require(len(raw) <= limit, "archive size")
    rows = measurements(root, binding["chosen"], cases, json.loads(raw))
    result = summary(rows)
    d.require(result == saved["summary"], "backward target analysis")
    d.require((dest / "paired.csv").read_bytes() == table(rows), "paired trial rows")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "audit"))
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=DEST)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--no-history", action="store_true", help="audit a source export")
    args = parser.parse_args()
    if args.action == "collect":
        print(collect(args.root, args.out, args.workers))
    else:
        print(audit(args.root, args.out, history=not args.no_history))


if __name__ == "__main__":
    main()
