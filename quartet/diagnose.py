"""Descriptive attribution from the portable study tables, after assessment."""

import argparse
import json
import tempfile
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from report import diagnostics, repair_chains

from . import check, decisions, protocol, recount

METHODS = ("rule", "matched", "fresh", "wrist")
STOPS = ("success", "empty", "interrupted", "fault", "entered", "lifted", "grasped", "no_grasp")


def classify(row):
    outcome = row["outcome"]
    if outcome in ("success", "empty", "interrupted"):
        return outcome
    if outcome in recount.FAULTS:
        return "fault"
    return next((k for k in ("entered", "lifted", "grasped") if row[k] != ""), "no_grasp")


def origin(run, slots):
    if not run["slot"]:
        return "empty"
    s = int(run["slot"])
    if s <= 3:
        return "founder"
    return {"initialize": "new_draw", "mutate": "mutation", "repair": "repair"}[
        slots[s - 1]["operation"]
    ]


def path(run, slots):
    selected = int(run["slot"] or 0)
    chain = set()
    while selected:
        chain.add(selected)
        parent = int(slots[selected - 1]["parent"] or 0)
        if not 0 <= parent < selected:
            raise ValueError("Invalid proposal ancestry")
        selected = parent
    return chain


def repairs(runs, slots):
    rows = []
    for run in runs:
        if run["arm"] != "wrist":
            continue
        records = slots[run["job"]]
        lineage = path(run, records)
        items = [
            {**r, "method": r["arm"], "successes": r["wins"], "output_tokens": r["output"] or "0"}
            for r in records
        ]
        for a in repair_chains.trace(items):
            selected = int(run["slot"] or 0) == a["slot"]
            rows.append(
                {
                    **a,
                    "group": int(run["group"]),
                    "rep": int(run["rep"]),
                    "usage_unknown": int(not records[a["slot"] - 1]["output"]),
                    "selected": int(selected),
                    "on_selected_path": int(a["slot"] in lineage),
                    "assessment_wins_if_selected": int(run["wins"]) if selected else None,
                }
            )
    return rows


def budget(rows):
    clipped = [r for r in rows if r["finish"] == "length"]
    return {
        "requests": len(rows),
        "output": recount.total(rows, "output"),
        "unknown": sum(not r["output"] for r in rows),
        "cutoffs": len(clipped),
        "truncated_output": recount.total(clipped, "output"),
    }


def trajectories(slots, starts):
    for arm in recount.ARMS:
        members = [s for s in slots.values() if s[0]["arm"] == arm]
        n = len(members)
        for k in range(1, len(members[0]) + 1):
            histories = [r[:k] for r in members]
            items = [r for h in histories for r in h]
            best = [int(h[-1]["best_wins"]) for h in histories]
            yield {
                "arm": arm,
                "slot": k,
                "searches": n,
                "charged_per_search": k * starts,
                "attempts": recount.total(items, "attempts"),
                "requests": sum(r["origin"] != "oversize" for r in items),
                "input": recount.total(items, "input"),
                "output": recount.total(items, "output"),
                "unknown": sum(not r["input"] for r in items),
                "eligible_searches": sum(bool(h[-1]["leader"]) for h in histories),
                "winning_searches": sum(b > 0 for b in best),
                "best_percent": 100 * sum(best) / (n * starts),
            }


def selections(data, slots, panels, weights):
    for run in data["runs"]:
        key = run["job"]
        outcomes = Counter(classify(r) for r in panels[key] if r["stage"] == "test")
        selected_path = path(run, slots[key])
        yield {
            **{
                k: run[k]
                for k in ("group", "rep", "job", "arm", "route", "slot", "policy", "score", "wins")
            },
            "origin": origin(run, slots[key]),
            "proposal_path": " ".join(map(str, sorted(selected_path))),
            "placement_edits": sum(int(r["placement_note"]) for r in slots[key]),
            **{f"stop_{k}": outcomes[k] for k in STOPS},
            **{name + "_units": int(weights[key, name]["deployed"]) for name in METHODS},
        }


def contributions(items, sites, field):
    # One row may contribute differently to both sides of the comparison.
    norm = decisions.UNITS * (len(items) // 8) * sites
    for value, group in groupby(sorted(items, key=lambda r: r[field]), key=lambda r: r[field]):
        rows = list(group)
        credits = {k: sum(r[k + "_units"] * int(r["wins"]) for r in rows) for k in METHODS}
        credits["primary"] = credits["rule"] - credits["matched"]
        credits["secondary"] = credits["rule"] - credits["fresh"]
        yield {
            field: value,
            "jobs": len(rows),
            "groups": " ".join(str(i) for i in sorted({int(r["group"]) for r in rows})),
            **{k + "_win_units": v for k, v in credits.items()},
            **{k + "_pp": 100 * v / norm for k, v in credits.items()},
        }


def route_table(items, sites):
    by_pair = {(r["rep"], r["arm"]): r for r in items}
    for arm in recount.ARMS:
        pairs = [r["rep"] for r in items if r["arm"] == arm and int(r["route"])]
        counts = {k: sum(int(by_pair[i, k]["wins"]) for i in pairs) for k in recount.ARMS}
        yield {
            "choice": arm,
            "pairs": len(pairs),
            "positions_per_arm": len(pairs) * sites,
            "wrist_wins": counts["wrist"],
            "fresh_wins": counts["fresh"],
            "wrist_minus_fresh_pp": 100 * (counts["wrist"] - counts["fresh"]) / (len(pairs) * sites)
            if pairs
            else None,
        }


def audit(flat, stats):
    sites = stats["layouts"]
    runs = flat["runs"]
    by_id = {r["job"]: r for r in runs}
    slots, panels = (recount.by_job(flat[k], by_id) for k in ("slots", "episodes"))
    weights = {(r["job"], r["method"]): r for r in flat["weights"]}
    items = list(selections(flat, slots, panels, weights))
    starts = stats["usage"]["search"] // len(flat["slots"])
    result = {
        "branches": items,
        "discovery": list(trajectories(slots, starts)),
        "by_source": list(contributions(items, sites, "policy")),
        "by_origin": list(contributions(items, sites, "origin")),
        "routes": list(route_table(items, sites)),
    }
    retries = repairs(runs, slots)
    if retries:
        result["repairs"] = retries
    total = decisions.UNITS * stats["quartets"] * sites
    for key in ("by_source", "by_origin"):
        for name in (*METHODS, "primary", "secondary"):
            expected = (
                stats["methods"][name]["rate_percent"]
                if name in METHODS
                else stats["contrasts"][name]["effect_pp"]
            )
            check.equal(sum(r[f"{name}_pp"] for r in result[key]), expected, name + " attribution")
    risk = {}
    for name in METHODS:
        stops = {k: sum(r[f"stop_{k}"] * r[name + "_units"] for r in items) for k in STOPS}
        recount.require(sum(stops.values()) == total, "outcome coverage")
        risk[name] = {k: 100 * v / total for k, v in stops.items()}
        check.equal(risk[name]["success"], stats["methods"][name]["rate_percent"], "success")
    operations = defaultdict(list)
    for slot in flat["slots"]:
        if slot["origin"] == "live":
            operations[slot["operation"]].append(slot)
    summary = {
        "paid": budget([s for s in flat["slots"] if s["origin"] == "live"]),
        "operations": {k: budget(v) for k, v in operations.items()},
        "attributed": {
            k: budget([s for s in flat["slots"] if s["arm"] == k and s["origin"] != "oversize"])
            for k in recount.ARMS
        },
        "repairs": {},
        "stops_percent": risk,
    }
    for k in (1, 2, 3):
        part = [r for r in retries if min(r["attempt"], 3) == k]
        summary["repairs"][str(k) if k < 3 else "3+"] = {
            "slots": len(part),
            "eligible": sum(r["status"] == "evaluated" for r in part),
            "jobs": len({r["job"] for r in part}),
            **{
                key: recount.total(part, key)
                for key in (
                    "alternative_available",
                    "selected",
                    "on_selected_path",
                    "output_tokens",
                    "usage_unknown",
                    "assessment_wins_if_selected",
                )
            },
        }
    return result, summary


def write(folder, flat, stats):
    tables, summary = audit(flat, stats)
    folder.mkdir()
    for key, rows in tables.items():
        diagnostics._csv(folder / f"{key}.csv", rows)
    diagnostics._json(folder / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=protocol.HERE / "diagnostics")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    check.check(protocol.HERE)
    flat, stats, _ = recount.load(protocol.HERE / "results")
    if args.verify:
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "diagnostics"
            summary = write(folder, flat, stats)
            same_directory(args.out, folder)
    else:
        summary = write(args.out, flat, stats)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
