"""Independent arithmetic and hand/object alignment for the cross-task diagnostic."""

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from contrast import check, windows

TASKS = ("peg", "assembly")
DRAWS = range(17)
METRICS = ("base", "event", *(f"control{i}" for i in DRAWS))
require = check.require


def eligible(t):
    return (
        t["stage"] in ("fork", "validation")
        and t["arm"] != "anchor"
        and t["run"] == "1"
        and t["fault"] == "0"
        and t["status"] == "matched"
    )


def holds(t, frames):
    """H is a post-action hand observation. Inspect the same physical time separately."""
    if t["stage"] == "test" or t["arm"] == "anchor" or t["fault"] != "0":
        return None
    h = int(t["hold"]) if t["hold"] else None
    require(
        bool(h) == (t["H"] == "1") and (h is None or 1 <= h <= len(frames)), "same H observation"
    )
    names = check.TAGS[t["task"]]

    def flag(name):
        return (
            None
            if h is None or name not in names
            else int(bool(frames[h - 1] & (1 << names.index(name))))
        )

    return {
        **{k: t[k] for k in (*windows.KEYS, "task", "H", "hold", "lift", "second_lift")},
        "eligible": int(eligible(t)),
        "first_at_H": flag("lifted" if t["task"] == "peg" else "piece_1_lifted"),
        "second_at_H": flag("piece_2_lifted"),
    }


def verify_risks(row, risks, control):
    values = {
        "base": risks["base"],
        "event": risks["event"],
        "control": risks[control],
        "control_minus_event": risks[control] - risks["event"],
        "base_minus_event": risks["base"] - risks["event"],
    }
    # Predictions and scores are published to ten decimal places.
    require(all(abs(float(row[k]) - v) < 1e-9 for k, v in values.items()), "same Brier scores")


def average(parts):
    require(parts, "at least one search with data")
    return {k: mean(r[k] for r in parts) for k in METRICS}


def evaluate(trials, predictions, scores, controls):
    units = defaultdict(set)
    train = defaultdict(list)
    test = {}
    for t in trials:
        task = t["task"]
        units[task].add(t["unit"])
        if not eligible(t):
            continue
        if t["stage"] == "fork":
            train[task].append(t)
        else:
            require(t["record"] not in test, "one validation example per record")
            test[t["record"]] = t

    expected = {(source, key) for source in TASKS for key in test}
    groups = defaultdict(list)
    for r in predictions:
        source, key = r["source"], r["record"]
        require((source, key) in expected, "validation coverage")
        expected.remove((source, key))
        t = test[key]
        require(
            all(t[k] == r[k] for k in (*windows.KEYS, "task", "steps", "lift")),
            "same physical label and program",
        )
        require(all(0 <= float(r[k]) <= 1 for k in METRICS), "finite probabilities")
        groups[source, t["task"], t["unit"]].append(r)
    require(not expected, "complete validation panel")
    index = {(r["source"], r["target"], r["unit"]): r for r in scores}
    require(len(index) == len(scores), "distinct reported scores")
    summaries = {}
    for source in TASKS:
        for target in TASKS:
            parts, combined = [], []
            for unit in [*sorted(units[target]), "mean"]:
                group = combined if unit == "mean" else groups[source, target, unit]
                row = index.pop((source, target, unit))
                require(
                    int(row["n_fit"]) == len(train[source])
                    and int(row["fit_lifts"]) == sum(int(t["lift"]) for t in train[source])
                    and int(row["n"]) == len(group)
                    and int(row["lifts"]) == sum(int(r["lift"]) for r in group),
                    "same source training and target evaluation counts",
                )
                if unit == "mean":
                    errors = average(parts)
                    if source != target:
                        summaries[source, target] = errors
                elif group:
                    errors = {
                        k: mean((float(r[k]) - int(r["lift"])) ** 2 for r in group) for k in METRICS
                    }
                    parts.append(errors)
                    combined.extend(group)
                else:
                    require(
                        not any(
                            row[k]
                            for k in (
                                "base",
                                "control",
                                "event",
                                "control_minus_event",
                                "base_minus_event",
                            )
                        ),
                        "no estimate for absent searches",
                    )
                    continue
                verify_risks(row, errors, "control0")
    require(not index, "no surplus groups")
    summaries["both", "both"] = average(list(summaries.values()))
    expected = {(source, target, i) for source, target in summaries for i in DRAWS}
    for r in controls:
        key = (r["source"], r["target"], int(r["draw"]))
        require(key in expected, "known sensitivity comparison")
        expected.remove(key)
        verify_risks(r, summaries[key[:2]], "control" + str(key[2]))
    require(not expected, "all sensitivity draws")


def audit(home=HERE, *, save=False):
    base = home / "results"
    trials = check.table(base / "trials.csv")
    fits = check.read(base / "decode_models.json")
    require(
        fits["scope"] == check.sha((home / "DECODE_RU.md").read_bytes()), "specified comparison"
    )
    scores = check.table(base / "decode_scores.csv")
    controls = check.table(base / "decode_controls.csv")
    evaluate(trials, check.table(base / "decode_predictions.csv"), scores, controls)
    directory = home / "replay"
    meta = check.read(directory / "physics.json")
    require(
        meta["binding"]["tables"] == check.sha((base / "trials.csv").read_bytes()), "same trials"
    )
    samples = []
    jobs = [t for t in trials if t["distinct"] == "1" and t["outcome"] != "interrupted"]
    for t, _, detail in check.batches(directory, "physics", meta, jobs):
        if row := holds(t, bytes.fromhex(detail["frames"])):
            samples.append(row)
    windows.emit(base / "targets.csv", samples, save)
    return scores, controls, samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    scores, controls, samples = audit(save=args.save)
    print(
        "Scores",
        len(scores),
        "comparisons",
        len(controls),
        "nonfault development episodes",
        len(samples),
    )
    for stage in ("fork", "validation"):
        missed = [
            r
            for r in samples
            if r["stage"] == stage
            and r["task"] == "assembly"
            and r["eligible"]
            and r["H"] == "1"
            and r["lift"] == "0"
        ]
        print(stage, "cap raised at H", sum(r["second_at_H"] for r in missed), "of", len(missed))


if __name__ == "__main__":
    main()
