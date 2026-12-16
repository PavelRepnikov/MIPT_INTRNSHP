"""Audit public feedback and compare current vision to a constant learned on other starts."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

from search import logs
from study import design, register

from . import diagnostics, entry_feedback, peg_figure
from .check_main import require, rows

HERE = Path(__file__).resolve().parent
SIGNAL = HERE / "results" / "peg-signal"
REGISTERED = HERE / "results" / "registered"
DEFAULT = HERE / "feedback" / "results"
METHODS = ("rigid", "constant", "wrist")


def public(sample):
    """Project the mixed audit record onto the public fields only."""
    tick, reason = sample["entry"], sample["reason"]
    if reason == "measured":
        return entry_feedback.Entry(
            tick, reason, tuple(sample["rigid"]["offset"]), tuple(sample["wrist"]["offset"])
        )
    return entry_feedback.Entry(tick, reason)


def charge(body):
    return len(json.dumps(body, allow_nan=False).encode())


def check_request(path, row, entries, extra):
    """Read the actual archived body and check the added bytes, without sending it."""
    req = logs.read(path)
    require(
        logs.digest(req) == row["request_sha256"]
        and req["slot"] == int(row["slot"])
        and req["operation"] == "mutate"
        and req["edit"]["allowed"] == "place"
        and req["edit"]["anchor"] == req["parent"] == int(row["anchor"]),
        "original placement request",
    )
    body = req["body"]
    original = json.dumps(body)
    other = entry_feedback.prototype(body, entries)
    rebuilt = json.loads(json.dumps(other))
    prefix, added, suffix = rebuilt["messages"][1]["content"].rsplit("\n\n", 2)
    rebuilt["messages"][1]["content"] = prefix + "\n\n" + suffix
    require(
        json.dumps(body) == original == json.dumps(rebuilt)
        and added == entry_feedback.text(entries)
        and charge(body) == int(row["request_bytes"])
        and charge(other) == charge(body) + extra,
        "offline request comparison",
    )


def compare(records, predictions):
    """The physical reference first enters the calculation at this scoring step."""
    results = []
    for sample, prediction in zip(records, predictions, strict=True):
        if prediction is None:
            results.append(None)
            continue
        truth = sample["reference"]["offset"]
        values = {k: math.dist(prediction[k], truth) for k in METHODS}
        require(all(math.isfinite(x) for x in values.values()), "reference positions")
        results.append(
            {
                **values,
                "other": prediction["other"],
                "improvement": values["constant"] - values["wrist"],
            }
        )
    return results


def describe(items):
    if not items:
        return {"pairs": 0}
    differences = [r["improvement"] for r in items]
    data = {
        "pairs": len(items),
        "smaller": sum(v > 0 for v in differences),
        "equal": sum(v == 0 for v in differences),
        "larger": sum(v < 0 for v in differences),
        "median_decrease": median(differences),
        "mean_decrease": mean(differences),
    }
    for k in METHODS:
        data[k] = {
            "median_mm": median(v[k] for v in items),
            "within_3": sum(v[k] <= 3 for v in items),
        }
    return data


def aggregate(items, scenes):
    groups = defaultdict(list)
    for r in items:
        groups[r["job"], r["anchor"]].append(r)
    searches = defaultdict(list)
    for (job, _), group in groups.items():
        searches[job].append({k: mean(r[k] for r in group) for k in METHODS})
    by_job = []
    for job, parents in sorted(searches.items()):
        averages = {k: mean(p[k] for p in parents) for k in METHODS}
        by_job.append(
            {
                "job": job,
                "parents": len(parents),
                **averages,
                "improvement": averages["constant"] - averages["wrist"],
            }
        )
    summary = {
        "overall": describe(items),
        "layouts": [
            {"scene": s, **describe([r for r in items if r["scene"] == s])} for s in scenes
        ],
        "parents": len(groups),
        "searches": len(by_job),
        "no_comparison_out_of_20": 20 - len(by_job),
        "no_comparison_out_of_30": 30 - len(by_job),
        "equal_weight": {k: mean(p[k] for p in by_job) for k in METHODS},
        "wrist_better_searches": sum(p["improvement"] > 0 for p in by_job),
        "constant_better_searches": sum(p["improvement"] < 0 for p in by_job),
    }
    return summary, by_job


def calculate(*, journal=None):
    layouts, scenes, prior = peg_figure.read(SIGNAL)
    samples = logs.read(SIGNAL / "samples.json")
    proposals = rows(REGISTERED / "proposals.csv")
    chosen = [
        p
        for p in proposals
        if p["task"] == design.PRIMARY[0]
        and p["method"] == "phase"
        and p["operation"] == "mutate"
        and p["allowed"] == "place"
    ]
    by_parent = defaultdict(list)
    for r in layouts:
        by_parent[r["job"], int(r["anchor"])].append(r)
    require(
        len(chosen) == 110 and len(by_parent) == 48 and len({j for j, _ in by_parent}) == 20,
        "complete B peg placement cohort",
    )
    examples, comparisons, assignments = [], [], []
    consumed = set()
    for (job, slot), records in by_parent.items():
        require([int(r["scene"]) for r in records] == scenes, "parent trial order")
        children = [p for p in chosen if p["job"] == job and int(p["anchor"]) == slot]
        slots = [p["slot"] for p in children]
        require(
            children
            and all(
                r["slots"].split() == slots
                and len(children) == int(r["uses"])
                and all(v["parent_policy"] == r["policy"] for v in children)
                for r in records
            ),
            "placement ancestry",
        )
        panel = [samples[r["record"]] for r in records]
        observations = [public(s) for s in panel]
        block = entry_feedback.text(observations)
        predictions = entry_feedback.predict(observations)
        # Bind the actual calls to the existing joint and image records. Each
        # hypothetical request is only a local copy with one extra string.
        extra = charge("\n\n" + block) - 2
        examples.append(
            {"job": job, "anchor": slot, "mutations": list(map(int, slots)), "text": block}
        )
        for row in children:
            if journal:
                path = logs.folder(journal / "search" / job, int(row["slot"])) / "request.json"
                check_request(path, row, observations, extra)
            used = int(row["request_bytes"])
            assignments.append(
                {
                    "job": job,
                    "anchor": slot,
                    "slot": int(row["slot"]),
                    "original": used,
                    "extra": extra,
                    "total": used + extra,
                    "fits": used + extra <= design.MAX_BYTES,
                    "original_request": row["request_sha256"],
                }
            )
            consumed.add((job, row["slot"]))
        errors = compare(panel, predictions)
        for record, result in zip(records, errors, strict=True):
            if result is None:
                continue
            require(
                all(round(result[k], 6) == record[k + "_mm"] for k in ("wrist", "rigid")),
                "match original errors",
            )
            comparisons.append(
                {"job": job, "anchor": slot, "scene": int(record["scene"]), **result}
            )
    require(len(consumed) == len(assignments) == len(chosen), "placement request count")
    main, jobs = aggregate(comparisons, scenes)
    sensitivity, _ = aggregate([r for r in comparisons if r["other"] >= 3], scenes)
    data = {
        "parent_samples": prior["cases"],
        "reasons": dict(Counter(r["reason"] for r in layouts)),
        "primary": main,
        "three_others": sensitivity,
        "requests": {
            "count": len(assignments),
            "parents": len(examples),
            "cap": design.MAX_BYTES,
            "fitting": sum(r["fits"] for r in assignments),
            **{
                k: {
                    "min": min(v[k] for v in assignments),
                    "median": median(v[k] for v in assignments),
                    "max": max(v[k] for v in assignments),
                    "sum": sum(v[k] for v in assignments),
                }
                for k in ("original", "extra", "total")
            },
        },
    }
    return data, examples, comparisons, jobs, assignments


def process(directory, *, verify, journal=None):
    data, text, comparisons, jobs, assignments = calculate(journal=journal)
    if not verify:
        directory.mkdir(parents=True, exist_ok=False)
    for name, payload in (("summary", data), ("examples", text)):
        file = directory / (name + ".json")
        if verify:
            require(json.loads(file.read_text()) == payload, "feedback " + name)
        else:
            diagnostics._json(file, payload)
    for name, table in (("comparisons", comparisons), ("searches", jobs), ("bytes", assignments)):
        file = directory / (name + ".csv")
        if verify:
            require(
                rows(file) == [{k: str(v) for k, v in x.items()} for x in table], "feedback " + name
            )
        else:
            diagnostics._csv(file, table)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--journal", action="store_true", help="Rebuild all original request bodies"
    )
    args = parser.parse_args()
    if not args.verify and not args.journal:
        parser.error("Use --journal when generating the tables")
    if args.directory.resolve().is_relative_to(register.ROOT.resolve()):
        parser.error("Keep feedback outside the sealed study")
    result = process(
        args.directory, verify=args.verify, journal=register.ROOT if args.journal else None
    )
    print("Measurements", result["primary"]["overall"])
    print("Requests", result["requests"])


if __name__ == "__main__":
    main()
