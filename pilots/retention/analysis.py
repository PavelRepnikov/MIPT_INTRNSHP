"""Summarize proposal exposure, generalization, archived skills and matched regressions."""

import argparse
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from discovery.design import check

from . import check as independent
from . import export, plan

ARMS = plan.ARMS
RULES = ("new", "anchors", "protected")
REACH = (
    "H",
    "grasp",
    "lift",
    "next",
    "after",
    "second_grasp",
    "second_lift",
    "ordered",
    "placement_lost",
    "placement_kept",
)
METRICS = ("success", "fault", *REACH)
BASE = ("unit", "case", "repeat", "task")
INTEGERS = {
    *METRICS,
    "case",
    "repeat",
    "turn",
    "v",
    "seed",
    "index",
    "distinct",
    "own",
    "slot",
    "order",
    "input_tokens",
    "output_tokens",
    "input_estimate",
    "level",
    "accepted",
    "versions",
    "different",
    "duplicate",
    "different_code",
    "reply",
    "complete",
    "mentions_X",
    "donor_source",
    "steps",
    "skill",
    "followed",
    "tokens",
    "donor_overlap",
    "commands",
    "assigned",
    "probes",
    "faults",
    "interrupted",
    "lost_probes",
    "rounded",
    "whole_recommended",
    "whole_alternate",
    "recommended_prefix",
    "alternate_prefix",
    "recommended_overlap",
    "alternate_overlap",
}
TIMES = {"seconds", "active_s", "episode_seconds", "probe_seconds", "policy_s"}


def parse(k, v):
    if not v:
        return None
    if k.startswith("step_") or k in INTEGERS:
        return int(v)
    if k in TIMES:
        return float(v)
    if v in ("True", "False"):
        return v == "True"
    return v


def table(base, name):
    # 'after' and 'hold' also name numeric observations in the episode log.
    labels = {"pairs": ("after",), "immediate": ("hold",)}.get(name, ())
    return [
        {k: (v or None) if k in labels else parse(k, v) for k, v in r.items()}
        for r in independent.table(base / (name + ".csv"))
    ]


def events(t):
    third, fourth = export.EVENTS[t["task"]][2:4]
    lift, goal = t["step_" + third], t["step_" + fourth]
    t["after"] = int(bool(lift and goal and goal >= lift))
    t["ordered"] = t["placement_lost"] = t["placement_kept"] = None
    if t["task"] == "assembly":
        last, lost = t["step_piece_2_lifted"], t["step_lost_insert"]
        t["ordered"] = int(bool(last and goal and last > goal and (not lost or last < lost)))
        # Count a first placement even when the object immediately leaves the goal.
        # "Kept" means no first loss until this recording ends, including early stops.
        t["placement_lost"] = int(bool(goal and lost))
        t["placement_kept"] = int(bool(goal and not lost))
    return t


def info(row):
    return {k: row[k] for k in BASE}


def metrics(task):
    return METRICS if task == "assembly" else METRICS[: METRICS.index("second_grasp")]


def panel(index, path, p, version):
    data = index.get((path, p, version), [])
    check(len(data) == (plan.SIZES[p] if version else 0), "fixed paired denominator")
    return data


def flags(data, metric, n):
    if not data:
        return [0] * n
    result = [x[metric] for x in data]
    check(len(result) == n and set(result) <= {0, 1}, "binary event " + metric)
    return result


def compare(before, after, metric, n):
    if before and after:
        check(
            [(x["seed"], x["index"]) for x in before] == [(x["seed"], x["index"]) for x in after],
            "same scenes within a pair",
        )
    a, b = flags(before, metric, n), flags(after, metric, n)
    joint = Counter(zip(a, b, strict=True))
    return {
        "n": n,
        "base": sum(a),
        "candidate": sum(b),
        "both": joint[1, 1],
        "gains": joint[0, 1],
        "losses": joint[1, 0],
        "neither": joint[0, 0],
        "delta_pp": round(100 * (sum(b) - sum(a)) / n, 6),
    }


def endpoints(groups, which):
    b, a = ARMS
    comparisons = {
        **{pool: (groups[pool][b], groups[pool][a]) for pool in RULES},
        "adapt_recent": (groups["anchors"][b], groups["new"][b]),
        "adapt_hold": (groups["anchors"][a], groups["new"][a]),
        "archive_to_recent": (groups["anchors"][a], groups["new"][b]),
        "fallback_recent": (groups["new"][b], groups["protected"][b]),
        "fallback_hold": (groups["new"][a], groups["protected"][a]),
    }
    return comparisons[which]


def contrasts(data, index, choices):
    path = data["unit"]
    for rule in (
        *RULES,
        "adapt_recent",
        "adapt_hold",
        "archive_to_recent",
        "fallback_recent",
        "fallback_hold",
    ):
        left, right = endpoints(choices, rule)
        a, b = (panel(index, path, "test", n) for n in (left, right))
        for m in metrics(data["task"]):
            yield {
                **data,
                "comparison": rule,
                "metric": m,
                "before": left,
                "after": right,
                **compare(a, b, m, 128),
            }


def programs(data, rows, index, choices):
    for row in rows.values():
        for v in row["versions"]:
            label = v["name"]
            scores = {
                **data,
                "version": label,
                "arm": row["arm"],
                "archive": row.get("archive"),
                "turn": row["turn"],
                "v": v["v"],
                "policy": v["policy"],
                "recommended": row.get("parent"),
                "selected": int(label in choices["new"].values()),
                "protected": int(label in choices["protected"].values()),
            }
            for p in plan.PHASES:
                trials = index.get((data["unit"], p, label), [])
                scores[p + "_n"] = len(trials)
                for m in METRICS:
                    scores[p + "_" + m] = (
                        sum(t[m] for t in trials) if trials and m in metrics(data["task"]) else None
                    )
                if p == "fork":
                    scores["reported_yes"] = sum(t["own"] == 1 for t in trials)
                    scores["reported_no"] = sum(t["own"] == 0 for t in trials)
            yield scores


def development(data, calls, versions, choices):
    start = choices["anchors"]
    for arm in ARMS:
        costs = {"calls": 0, "tokens": 0, "own_calls": 0, "own_tokens": 0}
        for turn in range(4):
            for row in calls:
                if row["turn"] == turn:
                    usage = (row["input_tokens"] or 0) + (row["output_tokens"] or 0)
                    costs["calls"] += 1
                    costs["tokens"] += usage
                    if row["arm"] == arm:
                        costs["own_calls"] += 1
                        costs["own_tokens"] += usage
            active = [v for v in versions if v["turn"] <= turn]
            pool = [v for v in active if v["version"] == start[arm] or v["arm"] == arm]
            newcomers = [v for v in pool if v["arm"] == arm]
            values = {
                **data,
                "arm": arm,
                "generation": turn,
                **costs,
                "assignments": sum(v["fork_n"] for v in active),
                "own_assignments": sum(v["fork_n"] for v in pool),
                "versions": len(newcomers),
            }
            for m in ("success", "H", "lift", "next"):
                values["best_" + m] = max(v["fork_" + m] for v in pool)
                values["descendant_" + m] = max((v["fork_" + m] for v in newcomers), default=0)
            yield values


def changes(data, versions, index):
    for v in versions:
        if v["arm"] == "anchor":
            continue
        for p in ("fork", "validation"):
            a, b = (panel(index, data["unit"], p, n) for n in (v["recommended"], v["version"]))
            for m in metrics(data["task"]):
                yield {
                    **data,
                    "stage": p,
                    "arm": v["arm"],
                    "turn": v["turn"],
                    "v": v["v"],
                    "parent": v["recommended"],
                    "child": v["version"],
                    "metric": m,
                    **compare(a, b, m, plan.SIZES[p]),
                }


def immediate(data, calls, index):
    for turn in (1, 2, 3):
        slots = {r["arm"]: r for r in calls if r["turn"] == turn}
        a, b = (slots[x] for x in ARMS)
        check(
            a["different"] == b["different"] and a["context"] == b["context"], "aligned treatment"
        )
        for p in ("fork", "validation"):
            left, right = (
                panel(index, data["unit"], p, r["name"] + ".0" if r["accepted"] else None)
                for r in (a, b)
            )
            for m in metrics(data["task"]):
                yield {
                    **data,
                    "stage": p,
                    "turn": turn,
                    "different": a["different"],
                    "both_accepted": int(bool(left) and bool(right)),
                    "recent": a["name"],
                    "hold": b["name"],
                    "metric": m,
                    **compare(left, right, m, plan.SIZES[p]),
                }


def aggregate(rows):
    if not rows:
        return None
    data = {
        k: sum(r[k] for r in rows)
        for k in ("n", "base", "candidate", "both", "gains", "losses", "neither")
    }
    check(
        data["base"] == data["both"] + data["losses"]
        and data["candidate"] == data["both"] + data["gains"],
        "contingency totals",
    )
    return {
        **data,
        "delta_pp": round(100 * (data["candidate"] - data["base"]) / data["n"], 6),
        "kept_pct": round(100 * data["both"] / data["base"], 6) if data["base"] else None,
    }


def scopes(rows):
    yield "all", rows
    for task in ("peg", "assembly"):
        yield task, [r for r in rows if r["task"] == task]
    for k in range(1, 6):
        yield "case_" + str(k), [r for r in rows if r["case"] == k]
        yield "except_" + str(k), [r for r in rows if r["case"] != k]
    for i in (1, 2):
        yield "repeat_" + str(i), [r for r in rows if r["repeat"] == i]


def totals(pairs):
    groups = defaultdict(list)
    for r in pairs:
        groups[r["comparison"], r["metric"]].append(r)
    for (rule, metric), rows in groups.items():
        for label, subset in scopes(rows):
            if subset:
                yield {
                    "comparison": rule,
                    "metric": metric,
                    "group": label,
                    "units": len(subset),
                    **aggregate(subset),
                }


def balance(calls, descent):
    paired = {}
    for turn in (1, 2, 3):
        data = [r for r in calls if r["turn"] == turn]
        paired[str(turn)] = {
            "pairs": len(data) // 2,
            "different": sum(r["different"] for r in data) // 2,
        }
    diff = [r for r in descent if r["different"]]
    return {
        "by_turn": paired,
        "different": len(diff) // 2,
        "different_sources": sum(x["different_code"] for x in diff) // 2,
        "followed_on_different": sum(r["recommended"] == r["reported"] for r in diff),
        "same_context_in_pair": sum(1 for c in calls if c["order"] == 1),
        "accepted": sum(r["accepted"] for r in calls),
        "completed": sum(r["complete"] for r in calls),
        "duplicates": sum(r["duplicate"] for r in calls),
        "versions": sum(r["versions"] for r in calls),
        "skills": sum(r["skill"] for r in calls),
        "mentions_X": sum(r["mentions_X"] for r in calls),
        "donor_source": sum(r["donor_source"] for r in calls),
        "child_with_donor_overlap": sum(bool(r["donor_overlap"]) for r in descent),
        "child_with_donor_comparable": sum(r["donor_overlap"] is not None for r in descent),
        "parent_cuts": sum(bool(r["cuts"]) for r in calls),
        "lengths": dict(Counter(str(r["level"]) for r in calls)),
        "parent": dict(
            Counter(
                "chosen"
                if r["recommended"] == r["reported"]
                else r["reported"]
                if r["reported"] in {"none", "unknown"}
                else "another"
                for r in calls
            )
        ),
        **{k: dict(Counter(x[k] for x in diff)) for k in ("motion_vote", "code_vote")},
    }


def costs(timing, calls):
    result = {}
    for p in (*plan.PHASES, "all"):
        data = [r for r in timing if r["stage"] == p or p == "all"]
        result[p] = {
            k: round(sum(r[k] for r in data), 6)
            for k in (
                "assigned",
                "distinct",
                "commands",
                "faults",
                "interrupted",
                "probes",
                "lost_probes",
                "rounded",
                "active_s",
                "episode_seconds",
                "probe_seconds",
            )
        }
        result[p]["partial"] = sum(int(r["partial"]) for r in data)
    result["model"] = {
        k: round(sum(t[k] or 0 for t in calls), 6)
        for k in ("input_tokens", "output_tokens", "seconds", "reply")
    }
    return result


def motions(trials):
    for p in (*plan.PHASES, "all"):
        for task in ("peg", "assembly"):
            group = [
                r
                for r in trials
                if r["task"] == task and (p == "all" or r["stage"] == p) and r["distinct"]
            ]
            for arm in ("anchor", "new", "all"):
                data = [
                    r for r in group if arm == "all" or (r["arm"] == "anchor") == (arm == "anchor")
                ]
                # The ranking charges every interruption as a fault. A missing
                # trajectory is not evidence that the fingers and the object stayed down.
                observed = [r for r in data if r["outcome"] != "interrupted"]
                for valid in ("recorded", "without_fault"):
                    rows = [r for r in observed if valid == "recorded" or not r["fault"]]
                    cross = Counter((r["lift"], r["H"]) for r in rows)
                    yield {
                        "stage": p,
                        "task": task,
                        "pool": arm,
                        "include": valid,
                        "interrupted": len(data) - len(observed),
                        "n": len(rows),
                        "true_positive": cross[1, 1],
                        "false_positive": cross[0, 1],
                        "false_negative": cross[1, 0],
                        "true_negative": cross[0, 0],
                        "own_yes": sum(t["own"] == 1 for t in rows),
                        "own_no": sum(t["own"] == 0 for t in rows),
                    }


def direction(source, stage, scope, task, paired):
    """Where the two records differ, does H favor the one that made progress?"""
    valid = [(a, b) for a, b in paired if not a["fault"] and not b["fault"]]
    lifts = [(a, b) for a, b in valid if a["lift"] != b["lift"]]
    both = [(a, b) for a, b in valid if a["lift"] and b["lift"]]
    target = [(a, b) for a, b in both if a["next"] != b["next"]]

    def compare(observations, event):
        return {
            event + "_different": len(observations),
            event + "_H_correct": sum(
                a["H"] == a[event] and b["H"] == b[event] for a, b in observations
            ),
            event + "_H_reversed": sum(
                a["H"] != a[event] and b["H"] != b[event] for a, b in observations
            ),
            event + "_H_both": sum(a["H"] == b["H"] == 1 for a, b in observations),
            event + "_H_neither": sum(a["H"] == b["H"] == 0 for a, b in observations),
        }

    return {
        "source": source,
        "stage": stage,
        "rounds": scope,
        "task": task,
        "pairs": len(paired),
        "valid": len(valid),
        **compare(lifts, "lift"),
        "both_lift": len(both),
        **compare(target, "next"),
        "next_gains": sum(b["next"] for _, b in target),
        "next_losses": sum(a["next"] for a, _ in target),
        "answers": len({(b["unit"], b["version"][0]) for _, b in target}),
    }


def directions(trials, calls):
    """Exploratory paired diagnostics on development panels only, never on test."""
    children = defaultdict(list)
    parent = {(r["unit"], r["name"]): r["recommended"] for r in calls}
    index = {}
    groups = defaultdict(list)
    for t in trials:
        if t["stage"] not in ("fork", "validation"):
            continue
        key = (t["unit"], t["stage"], t["index"])
        index[*key, t["version"]] = t
        if t["arm"] != "anchor":
            children[*key, t["version"][0]].append(t)
    for (unit, phase, slot, name), candidates in children.items():
        ordered = sorted(candidates, key=lambda x: x["v"])
        prior = index[unit, phase, slot, parent[unit, name]]
        check([t["v"] for t in ordered] == [0, 1, 2], "three proposals per scene")
        pairs = [("recommended", prior, child) for child in ordered]
        if all(r["outcome"] != "interrupted" for r in ordered):
            pairs.extend(("variants", a, b) for a, b in combinations(ordered, 2))
        for source, a, b in pairs:
            check(a["seed"] == b["seed"] and a["task"] == b["task"], "common start")
            for scope in ("all", "1-2") if b["turn"] < 3 else ("all",):
                for key in ("all", b["task"]):
                    groups[source, phase, scope, key].append((a, b))
    return [direction(*key, groups[key]) for key in sorted(groups)]


def winner_prompts(pairs, calls):
    """Describe the prompt exposure of frozen winners without making further choices."""
    via = {(c["unit"], c["name"]): c for c in calls}
    for r in pairs:
        if r["comparison"] != "new" or r["metric"] != "next":
            continue
        a, b = [via[r["unit"], r[k][0]] if r[k] else None for k in ("before", "after")]
        label = "no_pair"
        if a and b:
            if a["turn"] != b["turn"]:
                label = "different_rounds"
            else:
                check(a["context"] == b["context"], "one shared history")
                label = "identical" if a["recommended"] == b["recommended"] else "different_parent"
        row = {**info(r), "requests": label}
        for arm, k, answered in zip(ARMS, ("before", "after"), (a, b), strict=True):
            row[arm + "_version"] = r[k]
            for field in ("slot", "turn", "recommended"):
                row[arm + "_" + field] = answered[field] if answered else None
        yield {
            **row,
            "scenes": r["n"],
            "recent_next": r["base"],
            "hold_next": r["candidate"],
            "net_next": r["gains"] - r["losses"],
        }


def derive(base):
    verified = independent.verify(base.parent)
    inputs = independent.read(base / "journal.json")["files"]
    calls, timing, trials, descent = (
        table(base, k) for k in ("calls", "timing", "trials", "descent")
    )
    check(
        len(descent) == len(calls)
        and all(
            all(
                c[k] == d[k]
                for k in (
                    *BASE,
                    "arm",
                    "name",
                    "turn",
                    "recommended",
                    "accepted",
                    "mentions_X",
                    "different",
                    "reported",
                )
            )
            for c, d in zip(calls, descent, strict=True)
        ),
        "same paid proposals",
    )
    index = defaultdict(list)
    for t in trials:
        index[t["unit"], t["stage"], t["version"]].append(events(t))
    records = defaultdict(list)
    selections = inputs["choices.json"]["choices"]
    for path, selection in selections.items():
        own = [r for r in calls if r["unit"] == path]
        check(len(own) == 6, "three paired turns")
        data = info(own[0])
        rows = inputs[f"{path}/fork/{data['task']}/seal.json"]["data"]["rows"]
        entries = list(programs(data, rows, index, selection))
        records["programs"].extend(entries)
        records["pairs"].extend(contrasts(data, index, selection))
        records["learning"].extend(development(data, own, entries, selection))
        records["changes"].extend(changes(data, entries, index))
        records["immediate"].extend(immediate(data, own, index))
    records["totals"] = list(totals(records["pairs"]))
    records["markers"] = list(motions(trials))
    records["direction"] = directions(trials, calls)
    records["winner_prompts"] = list(winner_prompts(records["pairs"], calls))
    primary = {
        r["group"]: r
        for r in records["totals"]
        if r["comparison"] == "new" and r["metric"] == "success"
    }
    check(
        all(
            verified["primary"][k] == primary["all"][v]
            for k, v in (
                ("recent", "base"),
                ("hold", "candidate"),
                ("gain", "gains"),
                ("loss", "losses"),
                ("n", "n"),
            )
        ),
        "predeclared score",
    )
    rates = [primary[f"except_{k}"]["delta_pp"] for k in range(1, 6)]
    records["summary"] = {
        **verified,
        "exposure": balance(calls, descent),
        "cost": costs(timing, calls),
        "equal_task_pp": round(sum(primary[t]["delta_pp"] for t in ("peg", "assembly")) / 2, 6),
        "leave_one_case_range": [min(rates), max(rates)],
        "primary_pp": primary["all"]["delta_pp"],
    }
    return dict(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=export.OUT)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    outputs = derive(args.out)
    for name, value in outputs.items():
        export.write(args.out, name, value, args.save)
    print(outputs["summary"])


if __name__ == "__main__":
    main()
