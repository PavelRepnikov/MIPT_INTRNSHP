"""Registered success, development curves, message exposure and forecast coverage."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from discovery.design import check
from retention.analysis import costs, events, metrics, parse

from . import archive, dataset, export, exposure, plan, signals, stats
from . import check as independent

NUMBERS = {
    "run",
    "witness",
    "effect",
    "run_at",
    "witness_at",
    "effect_at",
    "samples",
    "checks",
    "after_checks",
    "line",
    "changed",
    "bet",
    "fallback",
    "standard_n",
    "paired_n",
    "standard_tokens",
    "paired_tokens",
    "close",
    "rise",
    "hold",
}
CATEGORIES = ("fault", "no_record", "unknown", "inactive", "no_later_check", "negative", "positive")
SCOPE = ("unit", "task", "case", "repeat")


def table(base, name):
    def cast(k, v):
        if k in NUMBERS or (k == "probe" and name == "calls"):
            return int(v) if v else None
        return parse(k, v)

    return [
        {k: cast(k, x) for k, x in row.items()} for row in independent.table(base / (name + ".csv"))
    ]


def organize(files, trials):
    design = files["manifest.json"]["design"]
    data = {
        **design,
        "files": files,
        "picks": files.get("choices.json", {}).get("choices", {}),
        "rows": {
            path: independent.stamp(files, path, u, "fork")["data"]["rows"]
            for path, u in design["units"].items()
        },
    }
    index = defaultdict(list)
    for t in trials:
        index[t["unit"], t["stage"], t["version"]].append(events(t))
    for (p, stage, _), group in index.items():
        check(
            [t["seed"] for t in group] == data["units"][p]["panels"][stage],
            "registered start order",
        )
    return data, dict(index)


def status(t):
    if t["fault"]:
        return "fault"
    if t["status"] != "matched":
        return "no_record"
    if t["run"] is None:
        return "unknown"
    if not t["run"]:
        return "inactive"
    if t["effect"] is None:
        return "no_later_check"
    return "positive" if t["effect"] else "negative"


def classify(t):
    run, first = t["run_at"], t["witness_at"]
    return {
        "category": status(t),
        "run_seen": int(run is not None),
        "run_dense": int(t["samples"] == t["steps"] and t["steps"] > 0),
        "early": int(first is not None and run is not None and first <= run),
        "untriggered": int(first is not None and run is None),
        "checked": int(t["effect"] is not None),
        "positive": int(t["effect"] == 1),
        "last_step": int(run is not None and run + 1 == t["steps"]),
        "strict": int(t["effect"] == 1 and first > run),
    }


def counts(trials):
    groups = Counter()
    for t in trials:
        c = classify(t)
        groups[c.pop("category")] += 1
        groups.update({"count_" + k: v for k, v in c.items()})
    check(sum(groups[k] for k in CATEGORIES) == len(trials), "exclusive episode states")
    return {
        "n": len(trials),
        **{k: groups[k] for k in CATEGORIES},
        **{
            "count_" + k: groups["count_" + k]
            for k in (
                "run_seen",
                "run_dense",
                "early",
                "untriggered",
                "checked",
                "positive",
                "last_step",
                "strict",
            )
        },
        **{
            "status_" + k: sum(t["status"] == k for t in trials)
            for k in ("matched", "missing", "invalid", "unavailable", "diverged")
        },
    }


def markers(trials):
    for stage in plan.PHASES:
        for label, subset in stats.groups(
            [t for t in trials if t["stage"] == stage and t["arm"] != "anchor"]
        ):
            for arm in (*plan.ARMS, "all"):
                data = [x for x in subset if arm == "all" or x["arm"] == arm]
                yield {"task": label, "arm": arm, "stage": stage, **counts(data)}


def details(data, index, calls):
    for c in calls:
        p = c["unit"]
        row = data["rows"][p][c["name"]]
        before = index[p, "fork", c["base"]]
        for v in row["versions"]:
            group = index[p, "fork", v["name"]]
            for t, old, diff in zip(group, before, v["compare"], strict=True):
                check(t["seed"] == old["seed"], "matched parent")
                valid = not t["fault"] and not old["fault"]
                start = t["run_at"]
                relation = "no_run"
                if not valid:
                    relation = "fault"
                elif start is not None:
                    if diff is None:
                        relation = "same"
                    elif diff == min(t["steps"], old["steps"]):
                        relation = "length"
                    else:
                        relation = (
                            "earlier"
                            if diff < start
                            else ("later" if diff > start else "same_step")
                        )
                yield {
                    "slot": c["slot"],
                    **{k: t[k] for k in (*SCOPE, "arm", "turn", "version", "v", "index", "record")},
                    "base": c["base"],
                    "declared": int(bool(c["reported"])),
                    "base_record": old["record"],
                    "first_difference": diff,
                    "timing": relation,
                    "changed": int(diff is not None) if valid else None,
                    "eligible": int(valid),
                    "status": t["status"],
                    **classify(t),
                    "run_at": start,
                    "effect_at": t["effect_at"],
                    **{
                        k + "_change": t[k] - old[k] if valid else None
                        for k in ("success", "H", "lift", "next", "after")
                    },
                }


def paired_checks(a, b):
    """Decompose a signed BET count, without assigning a negative to a missing value."""
    fields = ("both_checked", "both_i", "both_j", "i_without_j", "j_without_i")
    if not a and not b:
        return dict.fromkeys(fields)
    x = dict.fromkeys(fields, 0)
    for first, second in zip(a, b, strict=True):
        i, j = first["effect"], second["effect"]
        if i is not None and j is not None:
            x["both_checked"] += 1
            x["both_i"] += i
            x["both_j"] += j
        elif i == 1:
            x["i_without_j"] += 1
        elif j == 1:
            x["j_without_i"] += 1
    return x


def forecasts(data, index, calls):
    for c in calls:
        path, key = c["unit"], c["name"]
        row = data["rows"][path][key]
        guess = row["reports"]["bet"]
        bet = signals.bet(guess)
        usable = bool(bet and len(row["versions"]) == 3)
        info = {k: c[k] for k in ("slot", *SCOPE, "turn", "arm", "name", "accepted")}
        values = {"i": None, "j": None, "verdict": "unavailable"}
        if usable:
            i, j = bet
            values.update(i=i, j=j)
        for label, prefix in (("fork", "train"), ("validation", "val")):
            sides = []
            for side, variant in zip(("i", "j"), bet or (None, None), strict=True):
                panel = index[path, label, f"{key}.{variant}"] if usable else []
                sides.append(panel)
                evaluated = [{**t, **classify(t)} for t in panel]
                for metric in (
                    "positive",
                    "strict",
                    "checked",
                    "run_seen",
                    "success",
                    "fault",
                    "lift",
                    "next",
                ):
                    total = sum(t[metric] for t in evaluated)
                    values[f"{prefix}_{side}_{metric}"] = total if usable else None
            joint = paired_checks(*sides)
            values.update({prefix + "_" + k: v for k, v in joint.items()})
            if usable:
                for side, other in (("i", "j"), ("j", "i")):
                    check(
                        values[prefix + "_" + side + "_positive"]
                        == joint["both_" + side] + joint[side + "_without_" + other],
                        "positive split by simultaneous availability",
                    )
        if usable:
            a, b = values["val_i_positive"], values["val_j_positive"]
            values["verdict"] = "hit" if a > b else ("reversed" if a < b else "tie")
        yield {**info, "valid": int(bet is not None), "usable": int(usable), **values}


def programs(data, index):
    for path in data["order"]:
        unit = data["units"][path]
        winners = set(data["picks"][path]["new"].values())
        for name, (r, _) in dataset.versions(data["rows"][path]).items():
            for stage in plan.PHASES:
                if not (panel := index.get((path, stage, name))):
                    continue
                yield {
                    **dataset.metadata(path, unit),
                    "version": name,
                    "arm": r["arm"],
                    "turn": r["turn"],
                    "selected": int(name in winners),
                    "stage": stage,
                    "n": len(panel),
                    **{
                        k: sum(t[k] for t in panel) if k in metrics(unit["task"]) else None
                        for k in metrics("assembly")
                    },
                    **{
                        k: sum(t[k] == 1 for t in panel) if r["arm"] != "anchor" else None
                        for k in ("run", "witness", "effect")
                    },
                    "distinct": sum(t["distinct"] for t in panel),
                }


def learning(data, index, calls):
    """Report the cumulative best across *whole policies*, never the union of successes."""
    for p in data["order"]:
        unit = data["units"][p]
        for arm in plan.ARMS:
            versions = []
            initial = [n for n in dataset.versions(data["rows"][p]) if n[0] in "AB"]

            def top(names, key, stage="fork", p=p):
                return max((sum(t[key] for t in index[p, stage, n]) for n in names), default=0)

            spent = 0
            for turn in range(4):
                if turn:
                    c = next(
                        x for x in calls if x["unit"] == p and x["arm"] == arm and x["turn"] == turn
                    )
                    row = data["rows"][p][c["name"]]
                    versions.extend(v["name"] for v in row["versions"])
                    spent += (c["input_tokens"] or 0) + (c["output_tokens"] or 0)
                all_names = initial + versions
                trials = [t for n in versions for t in index[p, "fork", n]]
                yield {
                    **dataset.metadata(p, unit),
                    "arm": arm,
                    "calls": turn,
                    "tokens": spent,
                    "policies": len(versions),
                    "assignments": len(trials),
                    "distinct": sum(t["distinct"] for t in trials),
                    "shared": len(initial) * plan.SIZES["fork"],
                    "faults": sum(t["fault"] for t in trials),
                    "best": top(all_names, "success"),
                    "best_new": top(versions, "success"),
                    "best_validation": top(versions, "success", "validation"),
                    "best_lift": top(all_names, "lift"),
                    "best_new_lift": top(versions, "lift"),
                    "best_next": top(all_names, "next"),
                    "best_new_next": top(versions, "next"),
                }


def resources(calls, trials):
    for label, items in stats.groups(calls):
        for arm in plan.ARMS:
            sub = [c for c in items if c["arm"] == arm]
            runs = [t for t in trials if t["arm"] == arm and (label == "all" or label == t["task"])]
            yield {
                "task": label,
                "arm": arm,
                "calls": len(sub),
                **{
                    k: sum(c[k] or 0 for c in sub)
                    for k in (
                        "input_tokens",
                        "output_tokens",
                        "accepted",
                        "versions",
                        "reply",
                        "complete",
                        "followed",
                        "run",
                        "effect",
                        "bet",
                        "mentions_X",
                        "donor_source",
                        "changed",
                        "fallback",
                        "samples",
                    )
                },
                "first_changed": sum(c["changed"] for c in sub if c["turn"] == 1),
                "seconds": round(sum(c["seconds"] or 0 for c in sub), 6),
                **{
                    f"{stage}_{k}": sum(
                        t[k] if k != "assigned" else 1 for t in runs if t["stage"] == stage
                    )
                    for k in ("assigned", "distinct", "fault", "success")
                    for stage in plan.PHASES
                },
            }


def derive(base):
    files = independent.read(base / "journal.json")["files"]
    trials = table(base, "trials")
    calls = table(base, "calls")
    timing = table(base, "timing")
    data, index = organize(files, trials)
    cases = {c["case"]: c for c in independent.read(archive.FILE)["cases"]}
    pairs = list(stats.contrasts(data, index))
    reports = list(details(data, index, calls))
    bets = list(forecasts(data, index, calls))
    use = list(resources(calls, trials))
    check(len(bets) == plan.CAP, "all predictions")
    extra = exposure.build(data, index, calls, cases)
    outcomes = stats.primary(data["units"], pairs, files["result.json"])
    summary = {
        "study": plan.ID,
        "primary": outcomes,
        "cost": costs(timing, calls),
        "forecasts": dict(Counter(b["verdict"] for b in bets)),
        "training_action_relation": dict(Counter(x["timing"] for x in reports)),
        "families": sum(d["full_families"] for d in extra["delivery"]),
        "calls_with_X_match": sum(bool(o["donor_overlap"]) for o in extra["overlap"]),
        "complete_donor": sum(o["donor_overlap"] is not None for o in extra["overlap"]),
    }
    return {
        "summary": summary,
        "pairs": pairs,
        "totals": list(stats.totals(pairs)),
        "programs": list(programs(data, index)),
        "learning": list(learning(data, index, calls)),
        "budget": use,
        "signals": list(markers(trials)),
        "reports": reports,
        "forecast": bets,
        **extra,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=export.OUT)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    for name, value in derive(args.out).items():
        export.write(args.out, name, value, args.save)
        print(name, len(value))


if __name__ == "__main__":
    main()
