"""Audit the sealed evidence and publish tables without executing generated code."""

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from evaluator import simulator as sim
from experiments import records
from report.diagnostics import _csv, _json
from search import logs
from study import analysis, register, workflow

from . import decisions, metrics, protocol, runner, tables, tiebreak


def choices(allocation):
    return [
        {
            **{k: r[k] for k in ("group", "rep", "seed", "first", "choice", "other_view")},
            "different": int(r["mismatch"]),
            **{
                f"{arm}_{i}": item["arrivals"]
                for arm, view in r["views"].items()
                for i, item in enumerate(view, 1)
            },
        }
        for r in allocation["choices"]
    ]


def group_data(data, runs, stats, tie):
    ledger = {r["job"]: r for r in runs}
    methods = stats["methods"]
    weights, assignments, groups = [], [], []
    for i, (group, extra) in enumerate(
        zip(data["selection"]["groups"], tie["groups"], strict=True)
    ):
        members = [ledger[job] for job in group["jobs"]]
        scores = group["scores"]
        if scores != [r["score"] for r in members] or scores != extra["validation"]:
            raise ValueError("Invalid group score")
        base = {"group": i + 1}
        results = {}
        for name, method in group["methods"].items():
            options = method["assignments"]
            for order, bits in enumerate(options, 1):
                active, winners = decisions.winners(scores, bits)
                assignments.append(
                    {
                        **base,
                        "method": name,
                        "order": order,
                        "assignment": "".join("W" if b else "E" for b in bits),
                        "options": len(options),
                        "top_validation": scores[winners[0]],
                        "ties": len(winners),
                        "winning_positions": " ".join(str(j + 1) for j in winners),
                        "weight_per_winner": decisions.UNITS // (len(options) * len(winners)),
                        "sum_tied_wins": sum(members[j]["wins"] for j in winners),
                        "best_available_wins": max(members[j]["wins"] for j in active),
                    }
                )
            for j, run in enumerate(members):
                weights.append(
                    {
                        **base,
                        "method": name,
                        "position": j + 1,
                        "rep": run["rep"],
                        "arm": run["arm"],
                        "job": run["job"],
                        "policy": run["policy"],
                        "score": scores[j],
                        "wins": run["wins"],
                        "interrupted": run["interrupted"],
                        "entered": method["entered"][j],
                        "deployed": method["deployed"][j],
                        "tiebreak": extra["tiebreak"][j] if name == "rule" else None,
                    }
                )
            outcome = methods[name]
            results[name + "_percent"] = outcome["group_percent"][i]
            results[name + "_single_percent"] = outcome["single_group_percent"][i]
            results[name + "_hindsight_percent"] = outcome["hindsight_group_percent"][i]
        (bits,) = group["methods"]["rule"]["assignments"]
        groups.append(
            {
                **base,
                "assignment": "".join("W" if b else "E" for b in bits),
                "edits": sum(bits),
                "matched_options": len(group["methods"]["matched"]["assignments"]),
                "top_ties": sum(x > 0 for x in extra["uniform"]),
                "tie_changed": int(extra["uniform"] != extra["tiebreak"]),
                **results,
                **{k + "_pp": result["group_pp"][i] for k, result in stats["contrasts"].items()},
                "tie_difference_pp": stats["tiebreak"]["contrast"]["group_pp"][i],
            }
        )
    return {"weights": weights, "assignments": assignments, "groups": groups}


def costs(runs, weights):
    by_key = {r["job"]: r for r in runs}
    n = len(runs) // 8
    costs = {}
    for name in decisions.METHODS:
        rows = [r for r in weights if r["method"] == name]
        # All four entered searches must be paid for, including any with zero
        # probability of winning the validation competition.
        costs[name] = {
            key: sum(r["entered"] * by_key[r["job"]][key] for r in rows) / (n * decisions.UNITS)
            for key in ("input", "output", "unknown", "attempts")
        }
    return costs


def summary(data, flat, tie):
    identity = data["manifest"]["identity"]
    plan = identity["plan"]
    scores = metrics.analyze(data["selection"], data["test"], plan["panels"][sim.PEG]["test"])
    scores["tiebreak"] = tiebreak.analyze(tie, data["test"])
    flat["choices"] = choices(data["allocation"])
    flat.update(group_data(data, flat["runs"], scores, tie))
    usage = analysis.costs(data)
    episodes = flat["episodes"]
    if len(episodes) != usage["assigned"] or (
        sum(e["outcome"] == "interrupted" for e in episodes) != usage["lost_attempts"]
        or sum(e["outcome"] in ("unattempted", "empty") for e in episodes) != usage["unattempted"]
        or sum(e["steps"] for e in episodes) != usage["actions"]
        or sum(e["outcome"] == "success" for e in episodes) != usage["native"]
    ):
        raise ValueError("Accounting discrepancy")
    return {
        "study": plan["id"],
        "registration": identity["registration"],
        "allocation": logs.digest(data["allocation"]),
        "selection": logs.digest(data["selection"]),
        "tie_record": logs.digest(tie),
        "stages": data["stages"],
        "dispatch": data["dispatch"],
        "timing_differences": data["timing_differences"],
        "usage": usage,
        "cost_per_quartet": costs(flat["runs"], flat["weights"]),
        "edited": sum(r["choice"] == "wrist" for r in flat["choices"]),
        "different_execution_summaries": sum(r["different"] for r in flat["choices"]),
        "different_choices": sum(r["choice"] != r["other_view"] for r in flat["choices"]),
        "outcomes": {
            s: dict(Counter(r["outcome"] for r in episodes if r["stage"] == s))
            for s in workflow.STAGES
        },
        **scores,
    }


def write(data, root, folder, *, demo):
    if demo:
        tie = tiebreak.derive(data["selection"], data["search"])
    else:
        tie = tiebreak.verify(data)
    flat = tables.flatten(root, data)
    result = summary(data, flat, tie)
    for name, rows in flat.items():
        _csv(folder / f"{name}.csv", rows)
    _json(folder / "summary.json", result)
    _json(
        folder / "files.json",
        {
            "sha256": {p.name: records.file_hash(p) for p in sorted(folder.iterdir())},
            "rows": {k + ".csv": len(v) for k, v in flat.items()},
            "history": {}
            if demo
            else {
                p.relative_to(protocol.PROJECT).as_posix(): register.publication(p)
                for p in (protocol.LOCK, protocol.ALLOCATION, protocol.SELECTION, tiebreak.LOCK)
            },
        },
    )
    return result


def export(out, *, demo_root=None, verify=False):
    demo = demo_root is not None
    root = demo_root if demo else protocol.ROOT
    if not verify and out.exists():
        raise FileExistsError("Use a new directory or --verify")
    data = runner.run("test", demo_root=demo_root, audit=True)
    if not verify:
        out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=None if verify else out.parent) as temp:
        dest = Path(temp) / "tables"
        dest.mkdir()
        result = write(data, root, dest, demo=demo)
        if verify:
            if {p.name for p in dest.iterdir()} != {p.name for p in out.iterdir()}:
                raise ValueError("Unexpected table set")
            for path in dest.iterdir():
                if path.read_bytes() != (out / path.name).read_bytes():
                    raise ValueError(f"Different table {path.name}")
        else:
            dest.rename(out)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    result = export(args.out, demo_root=args.rehearsal, verify=args.verify)
    print(json.dumps({k: result[k] for k in ("study", "quartets", "layouts", "usage")}, indent=2))


if __name__ == "__main__":
    main()
