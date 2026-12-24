"""Compute paired layout effects and publish verifiable tables for the discovery pilot."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np

from report.evidence import _PRIVATE
from search import logs

from . import check, collect, evolution, prompts, registry, run, telemetry
from . import design as d
from .design import check as ensure

DATA = d.HERE / "results"
LABELS = {
    "peg": "Peg insertion",
    "kits": "Procedural kits",
    "assembly": "Three Piece Assembly D2",
    "hang": "ToolHang",
}
MEASURES = (
    ("transfer", "local"),
    ("local", "prefix"),
    ("transfer", "prefix"),
    ("prefix", "initial"),
    ("local", "initial"),
    ("transfer", "initial"),
    ("local", "local_v0"),
    ("transfer", "transfer_v0"),
)
FLAGS = {
    "peg": ("near", "grasped", "lifted", "entered"),
    "kits": ("near", "grasped", "lifted", "at_slot", "aligned"),
    "assembly": (
        "piece_1_near",
        "piece_1_grasped",
        "piece_1_lifted",
        "first_piece_assembled",
        "lost_insert",
        "piece_2_near",
        "piece_2_grasped",
        "piece_2_lifted",
    ),
    "hang": (
        "frame_near",
        "frame_grasped",
        "frame_lifted",
        "assembled",
        "lost_assembly",
        "tool_near",
        "tool_grasped",
        "tool_lifted",
        "hanging",
    ),
}


def num(x):
    return round(float(x), 6)


def wilson(x, n):
    if not 0 <= x <= n or not n:
        raise ValueError("A positive binomial denominator is required")
    z = NormalDist().inv_cdf(0.975)
    a = x / n
    scale = 1 + z * z / n
    mid = a + z * z / (2 * n)
    margin = z * math.sqrt(a * (1 - a) / n + z * z / (4 * n * n))
    return [num(100 * max(0, (mid - margin) / scale)), num(100 * min(1, (mid + margin) / scale))]


def summarize(test):
    """Layout uncertainty only. One common index array per task for every comparison."""
    rng = np.random.default_rng(d.BOOTSTRAP["rng"])
    draws = d.BOOTSTRAP["draws"]
    n = d.SIZES["test"]
    scores = []
    totals = {pair: [] for pair in MEASURES}
    means = {pair: np.zeros(draws) for pair in MEASURES}
    for key in d.TASKS:
        data = test[key]
        indices = rng.integers(0, n, size=(draws, n))
        wins = {}
        for arm in d.CHOICES:
            records = data["outcomes"][arm]
            counts = evolution.score(records)
            ensure(counts["n"] == n, "complete held-out panel")
            wins[arm] = np.array([r["result"] == "success" for r in records], dtype=np.int16)
            x = counts["success"]
            # A missing pool gives deterministic zeros in contrasts but supplies no
            # observations of a controller from which to estimate its success rate.
            absent = data["selected"][arm] is None
            if absent:
                ensure(
                    all(r["result"] == "interrupted" for r in records), "empty-pool placeholders"
                )
            lo, hi = (None, None) if absent else wilson(x, n)
            scores.append(
                {
                    "task": key,
                    "arm": arm,
                    "selected": data["selected"][arm],
                    "unavailable": n if absent else 0,
                    **counts,
                    "pct": num(100 * x / n),
                    "low": lo,
                    "high": hi,
                }
            )
        for pair in MEASURES:
            a, b = pair
            delta = wins[a] - wins[b]
            samples = delta[indices].mean(axis=1) * 100
            means[pair] += samples / len(d.TASKS)
            totals[pair].append(effect(key, a, b, delta, samples))
    comparisons = []
    for pair, group in totals.items():
        a, b = pair
        comparisons.extend(group)
        pooled = np.concatenate(
            [
                np.array(
                    [
                        int(x["result"] == "success") - int(y["result"] == "success")
                        for x, y in zip(t["outcomes"][a], t["outcomes"][b], strict=True)
                    ]
                )
                for t in test.values()
            ]
        )
        comparisons.append(effect("mean", a, b, pooled, means[pair]))
    return scores, comparisons


def effect(key, a, b, delta, distribution):
    lo, hi = np.percentile(distribution, [2.5, 97.5])
    return {
        "task": key,
        "a": a,
        "b": b,
        "n": len(delta),
        "gains": int((delta > 0).sum()),
        "losses": int((delta < 0).sum()),
        "difference_pp": num(delta.mean() * 100),
        "low": num(lo),
        "high": num(hi),
    }


def journal(root, receipts):
    calls = {}
    for s in d.schedule():
        folder = root / "requests" / s.name
        calls[s.name] = {k: logs.read(folder / f"{k}.json") for k in ("request", "response")}
    return {
        "receipt": logs.digest(receipts["test"]),
        "calls": calls,
        "decisions": {
            stage: {k: registry.load(root, stage, k, receipts) for k in d.TASKS}
            for stage in d.STAGES
        },
    }


def all_rows(record, key):
    return {
        name: r
        for stage in ("prefix", "fork")
        for name, r in record["decisions"][stage][key]["rows"].items()
    }


def programs(record):
    """Structural differences and matched physical differences are separate counts."""
    rows = {n: r for k in d.TASKS for n, r in all_rows(record, k).items()}
    output = []
    for s in d.schedule():
        row = rows[s.name]
        codes = prompts.outcomes(row)
        leader = row["leader"]
        gain = loss = keep = 0
        change = "rejected"
        if codes:
            change = "founder" if s.turn <= d.FOUNDERS else "no valid predecessor"
            if leader:
                name, idx = leader.split(".")
                before = prompts.outcomes(rows[name])[int(idx)]
                masked = rows[name]["code"]["without_numbers"]
                change = "numeric" if masked == row["code"]["without_numbers"] else "other syntax"
                for family in codes:
                    for current, earlier in zip(family, before, strict=True):
                        gain += int(current == "S" and earlier != "S")
                        loss += int(current != "S" and earlier == "S")
                        keep += int(current == earlier == "S")
        usage = row["usage"] or {}
        treatment = row["claims"].get("transfer", "")
        donors = [name for ids in s.peers().values() for name in ids if name in treatment]
        timing = row["first_move_diff"]
        output.append(
            {
                "task": s.key,
                "arm": s.arm,
                "turn": s.turn,
                "id": s.name,
                "leader": leader,
                "versions": len(codes),
                "issue": row["problem"],
                "syntax": change,
                "uses_probe": bool(row["code"].get("probe")),
                "donor_ids_in_claim": " ".join(donors),
                "training": " ".join(codes),
                "wins": sum(c.count("S") for c in codes),
                "faults": sum(c.count("E") for c in codes),
                "best": max([c.count("S") for c in codes], default=0),
                "gains": gain,
                "losses": loss,
                "retained": keep,
                "alternative_pairs": sum(len(r) for r in timing),
                "different_commands_or_length": sum(x is not None for r in timing for x in r),
                "abridged": record["calls"][s.name]["request"]["abridged"],
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "model_seconds": num(usage.get("seconds", 0)),
            }
        )
    return output


def learning(record):
    curves = []
    for task in d.TASKS:
        rows = all_rows(record, task)
        val = record["decisions"]["validation"][task]["outcomes"]
        for arm in d.ARMS:
            best = valid = attempts = 0
            for turn, name in enumerate(check.lineage(task, arm), 1):
                row = rows[name]
                for v in row["versions"]:
                    best = max(best, evolution.score(v["train"])["success"])
                    valid = max(valid, evolution.score(val[v["name"]])["success"])
                    attempts += len(v["train"])
                curves.append(
                    {
                        "task": task,
                        "arm": arm,
                        "call": turn,
                        "allocated_training": turn * d.VARIANTS * d.SIZES["train"],
                        "training_assignments": attempts,
                        "best_training": best,
                        "best_validation_posthoc": valid,
                    }
                )
    return curves


def diagnostics(result):
    """Keep measured wall times and bounded failure labels, never error messages."""
    data = result or {}
    ep, notes, fault = data.get("episode", {}), data.get("notes") or {}, data.get("fault") or {}
    return {
        "episode_seconds": num(ep["elapsed_s"]) if ep else None,
        "policy_seconds": num(ep["policy_s"]) if ep else None,
        "probe_seconds": num(notes["seconds"]) if notes else None,
        "worker_error": ep.get("error_type"),
        "exception": fault.get("exception"),
        "source_line": fault.get("line"),
    }


def traces(root, record, plan):
    assignments = []
    for key in d.TASKS:
        rows = all_rows(record, key)
        versions = {v["name"]: v for _, v in evolution.variants(rows.values())}
        for stage in d.STAGES:
            data = record["decisions"][stage][key]
            train = stage in ("prefix", "fork")
            seeds = plan["layouts"][key]["train" if train else stage]
            if train:
                groups = {
                    v["name"]: v["train"] for _, v in evolution.variants(data["rows"].values())
                }
            else:
                groups = data["outcomes"]
            for label, trials in groups.items():
                name = data["selected"][label] if stage == "test" else label
                for index, (seed, t) in enumerate(zip(seeds, trials, strict=True)):
                    policy = versions[name]["policy"] if name is not None else ""
                    packet = (
                        logs.read(collect.path_for(root / stage / key, policy, seed))
                        if policy
                        else None
                    )
                    result = packet and packet["result"]
                    ep = result["episode"] if result else {}
                    flags = ep.get("milestones", {})
                    ensure(set(flags) <= set(FLAGS[key]), "known private event names")
                    ensure(ep.get("outcome", "interrupted") == t["result"], "outcome binding")
                    events = " ".join(f"{e}={flags[e]}" for e in FLAGS[key] if e in flags)
                    observations = (result.get("notes") if result else None) or {}
                    tags = telemetry.kept(observations)
                    assignments.append(
                        {
                            "stage": stage,
                            "task": key,
                            "assignment": label,
                            "version": name,
                            "unavailable": name is None,
                            "index": index,
                            "seed": seed,
                            "outcome": t["result"],
                            "steps": len(ep.get("actions", [])),
                            "milestones": events,
                            "probe": observations.get("status", ""),
                            "readings": len(observations.get("events", [])),
                            "trace_counts": prompts.compact(tags) if tags is not None else "",
                            **diagnostics(result),
                            "motion_sha256": hashlib.sha256(
                                np.asarray(ep.get("actions", []), dtype="<f4").tobytes()
                            ).hexdigest()
                            if ep
                            else "",
                            "policy": policy,
                            "record": logs.digest(packet) if packet else "",
                        }
                    )
    return assignments


def failures(trials):
    for key in d.TASKS:
        for arm in d.CHOICES:
            records = [
                r
                for r in trials
                if r["stage"] == "test" and r["task"] == key and r["assignment"] == arm
            ]
            counters = [{e.split("=")[0] for e in r["milestones"].split()} for r in records]
            for label in FLAGS[key]:
                yield {
                    "task": key,
                    "arm": arm,
                    "ever": label,
                    "count": sum(label in s for s in counters),
                    "n": len(records),
                }


def cost(receipts):
    fields = (
        "assigned",
        "distinct",
        "commands",
        "interrupted",
        "faults",
        "probes",
        "lost_probes",
        "episode_seconds",
        "probe_seconds",
        "requests",
        "replies",
        "input_tokens",
        "output_tokens",
        "model_seconds",
    )
    return [
        {
            "stage": s,
            "task": key,
            "unavailable": (
                sum(v is None for v in meta["selected"].values()) * d.SIZES["test"]
                if s == "test"
                else 0
            ),
            **{f: meta.get(f, 0) for f in fields},
            "active_seconds": num(meta["timing"]["active_s"]),
            "partial": meta["timing"]["partial"],
        }
        for s, row in receipts.items()
        for key, meta in row["tasks"].items()
    ]


def tabular(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for data in rows:
        safe = {
            k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
            for k, v in data.items()
        }
        writer.writerow(safe)
    return stream.getvalue().encode()


def generate(root):
    receipts = {s: run.collect_stage(s, root) for s in d.STAGES}
    plan = logs.read(d.LOCK)["plan"]
    record = journal(root, receipts)
    raw = json.dumps(
        {**record, "checksum": logs.digest(record)}, separators=(",", ":"), allow_nan=False
    ).encode()
    ensure(not _PRIVATE.search(raw), "public journal")
    scores, effects = summarize(record["decisions"]["test"])
    trials = traces(root, record, plan)
    tables = {
        "programs": programs(record),
        "learning": learning(record),
        "trials": trials,
        "signals": list(telemetry.coverage(record, trials)),
        "events": list(failures(trials)),
        "scores": scores,
        "effects": effects,
        "cost": cost(receipts),
    }
    return {
        "journal.json": raw + b"\n",
        **{name + ".csv": tabular(data) for name, data in tables.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = generate(args.root)
    if not args.verify:
        args.out.mkdir(exist_ok=True, parents=True)
    for name, value in output.items():
        dest = args.out / name
        if not args.verify:
            with dest.open("xb") as stream:
                stream.write(value)
        ensure(dest.read_bytes() == value, name)
        print(name, len(value))


if __name__ == "__main__":
    main()
