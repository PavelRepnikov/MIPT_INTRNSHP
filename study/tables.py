"""Format sealed outcomes, including each zero-yield search and unexecuted assignment."""

import csv
import json
from collections import Counter
from statistics import mean

from . import analysis, design, plots, rehearsal


def _csv(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _json(path, values):
    with path.open("x") as stream:
        json.dump(values, stream, indent=2, allow_nan=False)
        stream.write("\n")


def _rows(data, plan):
    searches, curves, trials, proposals = [], [], [], []
    for job in design.jobs(plan):
        key = job.key
        run, val, test = (data[stage][key] for stage in ("search", "validation", "test"))
        meta = {
            "study": plan["id"],
            "job": key,
            "task": job.task,
            "repetition": job.repetition,
            "seed": job.seed,
            "method": job.condition,
        }
        decisions = {d["slot"]: d for d in run["decisions"]}
        for row in run["proposals"]:
            d = decisions.get(row["slot"], {})
            proposals.append(
                {
                    **meta,
                    **{
                        k: row.get(k)
                        for k in (
                            "slot",
                            "origin",
                            "shared_from",
                            "model",
                            "request_sha256",
                            "request_bytes",
                            "generation_s",
                            "operation",
                            "parent",
                            "anchor",
                            "allowed",
                            "status",
                            "policy",
                            "successes",
                            "simulator_calls",
                            "recovered",
                            "lost",
                        )
                    },
                    "parent_policy": d.get("policy"),
                    "phase": d.get("phase"),
                    "eligible": d.get("eligible"),
                    "flag": d.get("flagged"),
                    "votes": d.get("votes"),
                    "uncertain": d.get("uncertain"),
                    "stable_holds": d.get("stable_holds"),
                    "checks": json.dumps(d["checks"], sort_keys=True) if d else None,
                    "draw": d.get("draw"),
                    "redirected": d.get("redirected"),
                    "input_tokens": (row.get("usage") or {}).get("input"),
                    "output_tokens": (row.get("usage") or {}).get("output"),
                }
            )
        best = 0
        rates = []
        for point, panel in zip(run["curve"], val["curve"], strict=True):
            rate = panel["wins"] / len(panel["trials"])
            best = max(rate, best)
            rates.append(rate)
            curves.append(
                {
                    **meta,
                    **point,
                    "search_rate": point["wins"] / len(job.scenes),
                    "validation_rate": rate,
                    "best": best,
                    "selected": int(point["checkpoint"] == test["checkpoint"]),
                }
            )
        for panel in [*val["curve"], test]:
            for t in panel["trials"]:
                trials.append(
                    {
                        **meta,
                        "panel": "test" if panel is test else "validation",
                        "checkpoint": panel["checkpoint"],
                        "slot": panel["slot"],
                        "policy": panel["policy"],
                        "scene": t["scene"],
                        "outcome": t["outcome"],
                        "steps": t["steps"],
                        "events": json.dumps(t["events"], sort_keys=True),
                    }
                )
        searches.append(
            {
                **meta,
                "checkpoint": test["checkpoint"],
                "slot": test["slot"],
                "policy": test["policy"],
                "auc": float(analysis.area(rates, plan["checkpoints"])),
                "wins": test["wins"],
                "assigned": len(test["trials"]),
                "rate": test["wins"] / len(test["trials"]),
                "mutations": len(decisions),
                "eligible": sum(d["eligible"] for d in decisions.values()),
                "distinct_eligible": len(
                    {d["policy"] for d in decisions.values() if d["eligible"]}
                ),
                "flags": sum(d["flagged"] for d in decisions.values()),
                "redirects": sum(d["redirected"] for d in decisions.values()),
                **{
                    k: run["usage"][k]
                    for k in (
                        "simulator_calls",
                        "steps",
                        "input_tokens",
                        "output_tokens",
                        "geometry_s",
                        "ik_calls",
                        "unknown_usage",
                        "rejected",
                        "recovered",
                        "lost",
                    )
                },
            }
        )
    return searches, curves, trials, proposals


def _methods(data, searches):
    methods = {}
    for task in design.TASKS:
        methods[task] = {}
        for name in design.METHODS:
            rows = [r for r in searches if r["task"] == task and r["method"] == name]
            evidence = [t for r in rows for t in data["test"][r["job"]]["trials"]]
            eligible = {
                d["policy"]
                for r in rows
                for d in data["search"][r["job"]]["decisions"]
                if d["eligible"]
            }
            total = Counter()
            for row in rows:
                total.update(
                    {
                        key: row[key]
                        for key in (
                            "mutations",
                            "eligible",
                            "flags",
                            "redirects",
                            "rejected",
                            "recovered",
                            "lost",
                            "simulator_calls",
                            "steps",
                            "ik_calls",
                            "geometry_s",
                            "input_tokens",
                            "output_tokens",
                            "unknown_usage",
                        )
                    }
                )
            methods[task][name] = {
                "n": len(rows),
                "test_rate": mean(r["rate"] for r in rows),
                "mean_auc": mean(r["auc"] for r in rows),
                "no_program": sum(r["policy"] is None for r in rows),
                "distinct_eligible_parents": len(eligible),
                "zero_eligible_searches": sum(r["eligible"] == 0 for r in rows),
                "zero_flag_searches": sum(r["flags"] == 0 for r in rows),
                "zero_redirect_searches": sum(r["redirects"] == 0 for r in rows),
                "counts": dict(total),
                "redirect_rate": total["redirects"] / total["eligible"]
                if total["eligible"]
                else None,
                "progress": analysis.progress(evidence),
            }
    return methods


def _examples(trials):
    """First executed success and failure in repetition and manifest scene order."""
    examples = {
        task: {name: {"success": None, "failure": None} for name in ("phase", "clearance", "fresh")}
        for task in design.TASKS
    }
    # A stable sort keeps the registered scene order even for non-monotone IDs.
    for row in sorted(trials, key=lambda t: t["repetition"]):
        if row["panel"] != "test" or row["outcome"] in ("empty", "interrupted"):
            continue
        method = examples[row["task"]].get(row["method"])
        label = "success" if row["outcome"] == "success" else "failure"
        if method is not None and method[label] is None:
            method[label] = {k: row[k] for k in ("job", "scene", "policy", "outcome")}
    return examples


def export(data, destination):
    plan = data["manifest"]["identity"]["plan"]
    searches, curves, trials, proposals = _rows(data, plan)
    demo = plan["id"] == rehearsal.ID
    result = {
        "study": plan["id"],
        "scope": "software check only" if demo else "exploratory",
        "stages": data["stages"],
        "usage": analysis.costs(data),
        "methods": _methods(data, searches),
        "examples": _examples(trials),
        "contrasts": analysis.contrasts(data),
    }
    destination.mkdir(parents=True)
    for name, rows in [
        ("searches", searches),
        ("curves", curves),
        ("panels", trials),
        ("proposals", proposals),
    ]:
        _csv(destination / f"{name}.csv", rows)
    _json(destination / "summary.json", result)
    plots.outcomes(result["contrasts"], curves, destination, demo)
    return result
