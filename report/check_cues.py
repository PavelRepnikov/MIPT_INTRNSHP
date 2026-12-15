"""Cross-check ToolHang cue accuracy, leader choices and paired outcomes from released tables."""

import argparse
import json
import lzma
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from evaluator import simulator as sim
from search import evaluation, logs
from study import design

from .check_main import require, rows

CUES = ("lift", "carry", "strict", "tentative", "shaft")
OUTCOMES = ("lift", "native", "milestone", "fault")
SIDES = ("original", "alternative")


def first_signals(sample):
    """Use a lookup by grip and tick, independently of the observer's online pair scan."""
    history = {(s, t): visible for t, s, visible in sample["checks"]}
    require(len(history) == len(sample["checks"]), "one check per grip and tick")
    pairs = [
        (t, seen or history[s, t - 5]) for (s, t), seen in history.items() if (s, t - 5) in history
    ]
    monitor = sample["monitor"]["events"]
    return {
        "lift": monitor.get("lift"),
        "carry": monitor.get("carry"),
        "strict": sample["strict"],
        "tentative": min((t for t, _ in pairs), default=None),
        "shaft": min((t for t, supported in pairs if supported), default=None),
    }


def accuracy(folder, expected, plan):
    with lzma.open(folder / "samples.json.xz", "rt") as source:
        data = json.load(source)
    raw = data["samples"]
    require(data["identity"]["plan"] == logs.digest(plan), "replay plan")
    evidence = rows(folder / "episodes.csv")
    streams, assignments = {}, {}
    for entry in evidence:
        stream = entry["stream"]
        key = entry["job"], int(entry["slot"]), int(entry["scene"])
        require(stream in raw and key in expected and key not in assignments, "episode identity")
        sample, trial = raw[stream], expected[key]
        steps = int(trial["steps"])
        ticks = sample["positive"]
        signals = first_signals(sample)
        flags = json.loads(trial["events"])
        require(
            ticks == sorted(set(ticks))
            and all(1 <= t <= steps for t in ticks)
            and next(iter(ticks), None) == flags.get("frame_lifted")
            and entry["first_frame"] == str(flags.get("frame_lifted", ""))
            and entry["outcome"] == trial["outcome"]
            and entry["policy"] == trial["policy"]
            and entry["valid"] == str(trial["outcome"] not in evaluation.ERRORS)
            and entry["frame"] == str(bool(ticks))
            and entry["wrench"] == str("tool_lifted" in flags)
            and entry["assembled"] == str("assembled" in flags),
            "native cue labels",
        )
        for name, tick in signals.items():
            require(
                (tick is None or 1 <= tick <= steps)
                and entry[name] == ("" if tick is None else str(tick))
                and entry[name + "_during"] == str(tick in ticks),
                "reconstructed cue",
            )
        assignments[key] = entry
        streams.setdefault(stream, entry)
    require(
        set(assignments) == set(expected)
        and list(streams) == list(raw)
        and data["identity"]["streams"] == logs.digest(list(streams)),
        "cue coverage",
    )
    counts = []
    for group, records in (("streams", streams), ("records", assignments)):
        for subset in ("all", "valid"):
            entries = [r for r in records.values() if subset == "all" or r["valid"] == "True"]
            for cue in CUES:
                outcomes = Counter((r["frame"] == "True", bool(r[cue])) for r in entries)
                totals = {
                    "n": len(entries),
                    "tp": outcomes[True, True],
                    "fp": outcomes[False, True],
                    "fn": outcomes[True, False],
                    "tn": outcomes[False, False],
                    "during_lift": sum(r[cue + "_during"] == "True" for r in entries),
                    "false_with_wrench": sum(
                        r["wrench"] == "True" and r["frame"] == "False" and bool(r[cue])
                        for r in entries
                    ),
                }
                counts.append(
                    {
                        "group": group,
                        "subset": subset,
                        "cue": cue,
                        **{k: str(v) for k, v in totals.items()},
                    }
                )
    require(rows(folder / "accuracy.csv") == counts, "cue confusion counts")
    receipt = json.loads((folder / "replay.json").read_text())
    require(
        receipt["records"] == len(assignments)
        and receipt["distinct"] == len(streams)
        and receipt["timer"] == data["timer"]
        and not receipt["timer"]["running"]
        and receipt["worker_seconds"] == sum(x["seconds"] for x in raw.values()),
        "replay cost",
    )
    return list(assignments.values()), counts


def ranking(archive, signals):
    votes = Counter(row["slot"] for row in signals if row["valid"] == "True" and row["tentative"])
    candidates = archive["candidates"]
    selected = {}
    for side in SIDES:
        ranking = sorted(
            candidates,
            key=lambda x: (
                -x["successes"],
                -votes[str(x["slot"])] if side == "alternative" else 0,
                -x["progress"],
                x["slot"],
            ),
        )
        selected[side] = {k: ranking[0][k] for k in ("slot", "policy")}
    require(selected["original"]["slot"] == archive["original"], "published leader")
    return {
        "job": archive["job"],
        "repetition": archive["repetition"],
        **selected,
        "changed": selected["original"]["policy"] != selected["alternative"]["policy"],
        "counts": {str(r["slot"]): votes[str(r["slot"])] for r in candidates},
    }


def metrics(trials):
    events = [json.loads(t["events"]) for t in trials]
    return {
        "lift": sum("frame_lifted" in e for e in events),
        "milestone": sum("assembled" in e for e in events),
        "native": sum(t["outcome"] == "success" for t in trials),
        "fault": sum(t["outcome"] in evaluation.ERRORS for t in trials),
    }


def panel_checks(directory, plan, choices, trials):
    by_source = defaultdict(list)
    for row in trials:
        by_source[row["policy"]].append(row)
    require(
        set(by_source) == {s["policy"] for s in plan["schedule"]}
        and all(
            [int(r["scene"]) for r in cases] == plan["panels"][sim.TOOLHANG]
            for cases in by_source.values()
        ),
        "panel layouts",
    )
    scores = {p: metrics(cases) for p, cases in by_source.items()}
    summary = json.loads((directory / "summary.json").read_text())
    require(
        summary["study"] == plan["study"]
        and summary["usage"]["episodes"] == len(trials) == plan["episodes"]
        and summary["usage"]["requests"] == 0
        and summary["usage"]["counts"].get("lost_attempts", 0)
        == sum(r["outcome"] == "interrupted" for r in trials),
        "development assignment cost",
    )
    reported = summary["leaders"]
    require(reported["changed"] == sum(r["changed"] for r in choices), "different leaders")
    outputs = rows(directory / "leaders.csv")
    proposals = rows(directory / "programs.csv")
    programs = {(p["job"], int(p["slot"])): p for p in proposals}
    require(
        len(programs) == len(proposals) == sum(len(g["candidates"]) for g in plan["groups"]),
        "candidate count",
    )
    for g, choice, row in zip(plan["groups"], choices, outputs, strict=True):
        require(
            row["job"] == choice["job"] == g["job"]
            and row["method"] == g["method"]
            and row["repetition"] == str(g["repetition"])
            and row["changed"] == str(choice["changed"]),
            "job",
        )
        for p in g["candidates"]:
            original = programs[g["job"], p["slot"]]
            expected = {
                **p,
                **scores[p["policy"]],
                "tentative": choice["counts"][str(p["slot"])],
                **{side: choice[side]["policy"] == p["policy"] for side in SIDES},
            }
            require(all(original[k] == str(v) for k, v in expected.items()), "program outcomes")
        for metric in OUTCOMES:
            target = {s: scores[choice[s]["policy"]][metric] for s in SIDES}
            best = max(scores[x["policy"]][metric] for x in g["candidates"])
            diff = target["alternative"] - target["original"]
            require(
                all(
                    int(row[s + "_slot"]) == choice[s]["slot"] and int(row[s + "_" + metric]) == v
                    for s, v in target.items()
                )
                and int(row["max_" + metric]) == best
                and float(row[metric + "_delta_pp"]) == 5 * diff,
                "paired program scores",
            )
    for metric in OUTCOMES:
        blocks = []
        for rep in range(1, 6):
            block = [r for r in outputs if int(r["repetition"]) == rep]
            require(
                len(block) == 5 and {r["method"] for r in block} == set(design.METHODS), "all arms"
            )
            blocks.append(
                sum(int(r["alternative_" + metric]) - int(r["original_" + metric]) for r in block)
            )
        result = reported[metric]
        require(
            result["blocks_pp"] == blocks
            and result["effect_pp"] == mean(blocks)
            and result["any_in_pool"] == sum(int(r["max_" + metric]) > 0 for r in outputs),
            "paired estimate",
        )
        for side in SIDES:
            values = [int(r[side + "_" + metric]) for r in outputs]
            require(
                sum(values) == result[side]
                and sum(x > 0 for x in values) == result[side + "_jobs"]
                and result[side + "_missed"] == result["any_in_pool"] - result[side + "_jobs"],
                "selection coverage",
            )
    return summary


def verify(root):
    folder, source = root / "cues", root / "results"
    plan = logs.read(folder / "plan.json")
    proposals = {
        (r["job"], int(r["slot"])): r["policy"]
        for r in rows(source / "registered" / "proposals.csv")
        if r["task"] == sim.TOOLHANG
    }
    search = {}
    for row in rows(source / "diagnostics" / "search_trials.csv"):
        if row["job"].startswith(sim.TOOLHANG + "/") and row["outcome"] != "unattempted":
            key = row["job"], int(row["slot"]), int(row["scene"])
            search[key] = {**row, "policy": proposals[key[:2]]}
    require(len(search) == 1736 and len(proposals) == 250, "ToolHang trials")
    assignments, calibration = accuracy(folder / "search", search, plan)
    pairs = [ranking(g, [r for r in assignments if r["job"] == g["job"]]) for g in plan["groups"]]
    require(
        logs.read(folder / "search" / "choices.json")
        == {"plan": logs.digest(plan), "groups": pairs},
        "frozen decisions",
    )
    output = folder / "results"
    trials = rows(output / "trials.csv")
    panel = {
        (r["job"], int(r["slot"]), int(r["scene"])): r
        for r in trials
        if r["outcome"] != "interrupted"
    }
    require(len(panel) == sum(r["outcome"] != "interrupted" for r in trials), "distinct panel rows")
    _, measurements = accuracy(output, panel, plan)
    return calibration, measurements, panel_checks(output, plan, pairs, trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    _, _, result = verify(args.root)
    print("All recorded frame cues, search choices and fresh outcomes verified.")
    print(json.dumps(result["leaders"], indent=2))


if __name__ == "__main__":
    main()
