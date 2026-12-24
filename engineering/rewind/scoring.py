"""Verify complete attempts and score the fixed search and single-choice transfer."""

from collections import Counter, defaultdict

import numpy as np

from evaluator import simulator as sim
from report.approach import gap_mm
from search import logs

from . import design as d
from . import engine

BASE = -2
REPLAY = -1
ALTERNATIVES = tuple(range(32))
DRAWS = ALTERNATIVES[2:]
BOOTSTRAP = 2026121905


def eligible(record):
    episode = record["episode"]
    return (
        record["end"] is not None
        and episode["outcome"] == "truncated"
        and len(episode["actions"]) == 100
    )


def measure(parent, scene, move, record, original):
    """The native predicate alone determines a win. Distances are diagnostics."""
    first = original["episode"]
    ep, end = record["episode"], original["end"]
    steps = len(ep["actions"])
    d.require((ep["seed"], ep["task"], ep["limit"]) == (scene, sim.PEG, 100), "task and scene")
    d.require(
        len(ep["state_hashes"]) == steps + 1 and len(record["tip"]) == steps <= 100,
        "trace lengths",
    )
    if steps:
        a = np.asarray(ep["actions"])
        d.require(a.shape == (steps, 7) and np.isfinite(a).all() and abs(a).max() <= 1, "commands")
    if ep["outcome"] == "truncated":
        d.require(ep["truncated"] and steps == 100, "time limit")
    win = ep["outcome"] == "success"
    gaps = [gap_mm(p, record["radius"]) for p in record["tip"]]
    d.require(
        [t for t, gap in enumerate(gaps, 1) if gap == 0] == ([steps] if win else []),
        "native outcome and private distance",
    )
    changed = None
    if move == BASE:
        d.require(
            record["policy"] == parent["policy"] and engine.trigger(record["public"], ep) == end,
            "original program and warning",
        )
    else:
        d.require(end is not None, "missing prefix")
        engine.match(original, record, len(first["actions"]) if move == REPLAY else end)
        if move == REPLAY:
            d.require(
                all(ep[k] == first[k] for k in first if k not in ("elapsed_s", "policy_s")),
                "unchanged replay",
            )
        else:
            d.require(
                steps > end and ep["outcome"] in ("success", "truncated", "terminated"),
                "complete continuation",
            )
            old = first["actions"]
            changed = next(
                (i + 1 for i in range(end, steps) if i >= len(old) or old[i] != ep["actions"][i]),
                None,
            )
    nearest = min(gaps, default=None)
    return {
        "parent": parent["id"],
        "scene": scene,
        "move": move,
        "trigger": end,
        "outcome": ep["outcome"],
        "win": int(win),
        "steps": steps,
        "changed": changed,
        "refit": record.get("refitted"),
        "at_warning_mm": round(gaps[end - 1], 6) if end else None,
        "nearest_mm": round(nearest, 6) if nearest is not None else None,
        "closest_step": gaps.index(nearest) + 1 if gaps else None,
        "entered": ep["milestones"].get("entered"),
        "prefix": logs.digest(ep["state_hashes"][: end + 1]) if end else None,
        "actions": logs.digest(ep["actions"]),
        "states": logs.digest(ep["state_hashes"]),
    }


def search(rows):
    by_case, by_move = defaultdict(dict), defaultdict(list)
    for row in rows:
        key = row["parent"], row["scene"]
        m = row["move"]
        d.require(m not in by_case[key], "duplicate branch")
        by_case[key][m] = row
        by_move[m].append(row)
    parents = sorted({p for p, _ in by_case})
    d.require(
        len(parents) == d.GROUPS
        and Counter(p for p, _ in by_case) == {p: d.CASES for p in parents},
        "four stalls per controller",
    )
    for group in by_case.values():
        d.require(set(group) == {REPLAY, *ALTERNATIVES}, "complete branch set")
        d.require(group[REPLAY]["outcome"] == "truncated", "original failure")
        d.require(len({r["prefix"] for r in group.values()}) == 1, "matched prefixes")
    scores = []
    for m in ALTERNATIVES:
        wins = [r for r in by_move[m] if r["win"]]
        scores.append(
            {
                "move": m,
                "wins": len(wins),
                "parents": len({r["parent"] for r in wins}),
                "commands_after_warning": sum(r["steps"] - r["trigger"] for r in wins),
            }
        )
    # Private distances and test outcomes have no role in the decision.
    best = min(
        scores[2:],
        key=lambda row: (-row["wins"], -row["parents"], row["commands_after_warning"], row["move"]),
    )
    cases = []
    for (p, s), group in sorted(by_case.items()):
        successes = [m for m in ALTERNATIVES if group[m]["win"]]
        cases.append(
            {
                "parent": p,
                "scene": s,
                "trigger": group[REPLAY]["trigger"],
                "straight": group[0]["win"],
                "center": group[1]["win"],
                "selected": group[best["move"]]["win"],
                "draw_wins": sum(m in DRAWS for m in successes),
                "rescued": int(bool(successes)),
                "winners": successes,
                "original_mm": group[REPLAY]["nearest_mm"],
                "best_mm": min(group[m]["nearest_mm"] for m in ALTERNATIVES),
                "distinct": len({group[m]["actions"] for m in ALTERNATIVES}),
            }
        )
    recovered = [r for r in cases if r["rescued"]]
    draws = [r for r in cases if r["draw_wins"]]
    return {
        "selected": best["move"],
        "scores": scores,
        "cases": cases,
        "rescued": len(recovered),
        "controllers": len({r["parent"] for r in recovered}),
        "numerical": len(draws),
        "numerical_controllers": len({r["parent"] for r in draws}),
        "beyond_references": sum(not r["straight"] and not r["center"] for r in draws),
        "total_wins": sum(s["wins"] for s in scores),
        "single_uniform_numerical": sum(r["draw_wins"] for r in cases) / (len(cases) * len(DRAWS)),
    }


def compare(cases, candidate, reference):
    """Paired layout bootstrap conditional on this fixed set of ten controllers."""
    clusters = defaultdict(list)
    for r in cases:
        clusters[r["scene"]].append(r[candidate] - r[reference])
    deltas = np.array([np.mean(v) for _, v in sorted(clusters.items())])
    draws = np.random.default_rng(BOOTSTRAP).choice(deltas, size=(10000, len(deltas)))
    interval = np.quantile(100 * draws.mean(axis=1), [0.025, 0.975])
    return {
        "wins": sum(r[candidate] for r in cases),
        "gains": sum(r[candidate] > r[reference] for r in cases),
        "losses": sum(r[candidate] < r[reference] for r in cases),
        "delta_pp": float(100 * deltas.mean()),
        "layout_interval_pp": interval.tolist(),
        "better_controllers": sum(
            sum(r[candidate] - r[reference] for r in cases if r["parent"] == p) > 0
            for p in {r["parent"] for r in cases}
        ),
    }


def paired(rows, training, chosen):
    d.require(chosen in DRAWS, "one selected draw")
    by_case = defaultdict(dict)
    for r in rows:
        key = r["parent"], r["scene"]
        d.require(r["move"] not in by_case[key], "duplicate assessment")
        by_case[key][r["move"]] = r
    methods = {"original": BASE, "straight": 0, "center": 1, "selected": chosen}
    results = []
    for (p, s), group in sorted(by_case.items()):
        first = group[BASE]
        alerted = first["trigger"] is not None
        d.require(
            set(group) == (set(methods.values()) if alerted else {BASE}), "assignment coverage"
        )
        r = {
            "group": "seen" if p in training else "new",
            "parent": p,
            "scene": s,
            "trigger": first["trigger"],
        }
        for name, m in methods.items():
            r[name] = group[m if alerted else BASE]["win"]
        results.append(r)
    return results


def assessment(pairs):
    report = {}
    for group in ("seen", "new"):
        data = [r for r in pairs if r["group"] == group]
        d.require(
            len(data) == d.GROUPS * d.ASSESS and len({r["scene"] for r in data}) == d.ASSESS,
            "matched assessment size",
        )
        report[group] = {
            "starts": len(data),
            "triggers": sum(r["trigger"] is not None for r in data),
            "original": sum(r["original"] for r in data),
            "straight": compare(data, "straight", "original"),
            "center": compare(data, "center", "original"),
            "selected": compare(data, "selected", "original"),
            "vs_straight": compare(data, "selected", "straight"),
            "vs_center": compare(data, "selected", "center"),
        }
    return report
