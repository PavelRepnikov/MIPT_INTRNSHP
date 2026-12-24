"""Small result tables derived from the committed choices, without loading a simulator."""

from collections import Counter
from statistics import median

from search import logs

from . import design as d
from . import evolution as ev
from . import stats
from .policy import require

METHOD = {"joint": "Joint", "staged": "One stage at a time", "blind": "Numerical only"}
LABEL = {
    "selected": "Selected challenger",
    "incumbent": "Prior controller",
    "incumbent_rescue": "Prior with recovery",
    "start": "Initial controller",
    "start_grasp": "Initial grasp",
    "start_approach": "Initial approach",
    "no_refit": "No wrist refit",
    "start_grasp_no_refit": "Initial grasp and no refit",
    "no_rescue": "No recovery",
    "rewind": "P08 with move 22",
    "step8": "Search 1116-10",
}


def load():
    lock = logs.read(d.LOCK)
    plan = lock["plan"]
    stages = {}
    previous = logs.digest(lock)
    for name in d.STAGES:
        receipt = logs.read(d.RECEIPTS[name])
        require(receipt["previous"] == previous and receipt["stage"] == name, "report order")
        stages[name] = receipt
        previous = logs.digest(receipt)
    final = stages["assessment"]["data"]
    require(final["contrasts"] == stats.assess(plan, final), "paired analysis")
    return plan, stages


def accounting(stages):
    items = []
    for k, r in stages.items():
        calls = list(r["calls"].values())
        items.append(
            {
                "stage": k,
                "layouts": len(r["layouts"]),
                "assigned": r["assignments"],
                "executions": r["executions"],
                "commands": r["commands"],
                "policy_faults": r["errors"],
                "interrupted": r["interruptions"],
                "rounded": r["rounded_resets"],
                "active_s": round(r["timing"]["active_s"], 3),
                "lower_bound": int(r["timing"]["partial"]),
                "episode_s": round(r["worker_episode_seconds"], 3),
                "model_slots": len(calls),
                "answers": sum(a["status"] == "response" for a in calls),
                "parsed": sum(a["parsed"] == "parsed" for a in calls),
                "input_tokens": sum(a.get("input_tokens", 0) for a in calls),
                "output_tokens": sum(a.get("output_tokens", 0) for a in calls),
                "provider_s": round(sum(a.get("seconds", 0) for a in calls), 3),
            }
        )
    return items


def compact(row):
    return {k: row[k] for k in ("policy", "starts", "wins", "errors", "win_steps")}


def trials(panel, source, choices, group=None, method=None):
    """Mark the cumulative winner under the registered tie break."""
    for i, r in enumerate(source):
        leader = min(source[: i + 1], key=ev.rank)
        yield {
            "group": group,
            "method": method,
            "panel": panel,
            "position": i + 1,
            "slot": r["slot"],
            "origin": r["origin"],
            "parent": r["parent"],
            "changed": " ".join(r["changed"]),
            "advanced": int(r["slot"] in choices),
            "leader_slot": leader["slot"],
            "best_wins": leader["wins"],
            **compact(r),
            **r["recipe"],
        }


def searches(groups):
    rows = []
    for group, g in enumerate(groups, 1):
        for m in ev.METHODS:
            path = g["methods"][m]
            rows.extend(
                trials("screen", path["screen"], {r["slot"] for r in path["validate"]}, group, m)
            )
            rows.extend(trials("validate", path["validate"], {path["choice"]["slot"]}, group, m))
    return rows


def refinement(refined):
    return [
        *trials("tune", refined["tune"], {r["slot"] for r in refined["confirm"]}),
        *trials("confirm", refined["confirm"], {refined["choice"]["slot"]}),
    ]


def ancestry(screen, slot):
    """Follow a single path back to a model draw, numerical draw or reference."""
    path = []
    while slot is not None:
        require(slot == screen[slot]["slot"] and (not path or 0 <= slot < path[-1]), "lineage")
        path.append(slot)
        slot = screen[slot]["parent"]
    return list(reversed(path))


def by_search(groups, final):
    rows = []
    for group, g in enumerate(groups, 1):
        for method in ev.METHODS:
            path = g["methods"][method]
            screen = path["screen"]
            choice = path["choice"]
            slot = choice["slot"]
            row = final["groups"][f"{g['seed']}/{method}"]
            require(row["policy"] == choice["policy"], "chosen finalist")
            rows.append(
                {
                    "group": group,
                    "seed": g["seed"],
                    "method": method,
                    "slot": slot,
                    "ancestry": " ".join(map(str, ancestry(screen, slot))),
                    "screen_unique": len({r["policy"] for r in screen}),
                    "screen_best": max(r["wins"] for r in screen),
                    "screen_wins": screen[slot]["wins"],
                    "validation_wins": choice["wins"],
                    **compact(row),
                    **choice["recipe"],
                }
            )
    return rows


def methods(entries, curves):
    summary = {}
    for m in ev.METHODS:
        choices = [r for r in entries if r["method"] == m]
        wins = [r["wins"] for r in choices]
        train = [r for r in curves if r["method"] == m and r["panel"] == "screen"]
        front = []
        for i in range(1, ev.SLOTS + 1):
            rows = [r for r in train if r["position"] == i]
            require(len(rows) == len(choices), "all search histories")
            front.append(sum(r["best_wins"] for r in rows))
        summary[m] = {
            "wins": sum(wins),
            "starts": sum(r["starts"] for r in choices),
            "errors": sum(r["errors"] for r in choices),
            "min_wins": min(wins),
            "median_wins": median(wins),
            "max_wins": max(wins),
            "screen_unique": sum(r["screen_unique"] for r in choices),
            "screen_front": front,
            "per_group": wins,
            "validation_wins": sum(r["validation_wins"] for r in choices),
            "refits": dict(sorted(Counter(str(r["looks"]) for r in choices).items())),
        }
    return summary


def comparisons(final):
    values = final["contrasts"]

    def pack(target, other, v):
        return {
            "policy": target,
            "compared_with": other,
            "paired": v["n"],
            "gained": v["gains"],
            "lost": v["losses"],
            "unchanged": v["n"] - v["gains"] - v["losses"],
            "delta": v["delta"],
            "delta_pp": round(100 * v["delta"] / v["n"], 6),
            "low_pp": round(100 * v["interval"][0], 6),
            "high_pp": round(100 * v["interval"][1], 6),
        }

    return [pack("joint", name, v) for name, v in values["joint_minus"].items()] + [
        pack("selected", name, v) for name, v in values["selected_minus"].items()
    ]


def outcomes(plan, groups, final):
    """Single layout per row for re-analysis in an ordinary spreadsheet."""
    positions = {}
    for i, g in enumerate(groups, 1):
        for m in ev.METHODS:
            positions[f"{m}_{i:02}"] = final["groups"][f"{g['seed']}/{m}"]["outcomes"]
    constraints = final["policies"]
    return [
        {
            "layout": j + 1,
            "seed": seed,
            **{k: constraints[k]["outcomes"][j] for k in LABEL},
            **{k: (v[j] if j < plan["overlap"] else None) for k, v in positions.items()},
        }
        for j, seed in enumerate(plan["assessment"])
    ]


def tables(plan, stages):
    groups = stages["search"]["data"]["groups"]
    selected = stages["refine"]["data"]
    final = stages["assessment"]["data"]
    curves = searches(groups)
    entries = by_search(groups, final)
    reports = methods(entries, curves)
    totals = accounting(stages)
    return {
        "search": curves,
        "finalists": entries,
        "refinement": refinement(selected),
        "comparisons": comparisons(final),
        "outcomes": outcomes(plan, groups, final),
        "cost": totals,
        "policies": [{"name": k, **compact(final["policies"][k])} for k in LABEL],
    }, reports
