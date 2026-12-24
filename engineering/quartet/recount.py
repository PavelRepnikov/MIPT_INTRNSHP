"""Independently reconstruct the program choices from CSV, without the collector."""

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ARMS = ("fresh", "wrist")
TASK = "PegInsertionSide-v1"
FAULTS = {"policy_timeout", "policy_error", "invalid_action"}
NOT_EXECUTED = {"empty", "unattempted", "interrupted"}
OUTCOMES = NOT_EXECUTED | FAULTS | {"success", "truncated", "terminated", "step_limit"}
STAGES = ("search", "validation", "test")
SHEETS = ("runs", "slots", "episodes", "checkpoints", "choices", "groups", "weights", "assignments")


def require(ok, where):
    if not ok:
        raise ValueError(f"Inconsistent {where}")


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def locked(path):
    data = json.loads(path.read_bytes())
    require(data.pop("checksum") == digest(data), path)
    return data


def load(folder):
    files = json.loads((folder / "files.json").read_bytes())
    tables = {}
    for name in SHEETS:
        path = folder / f"{name}.csv"
        with path.open(newline="") as stream:
            tables[name] = list(csv.DictReader(stream))
        require(len(tables[name]) == files["rows"][path.name], path.name)
    expected = {f"{k}.csv" for k in SHEETS} | {"summary.json"}
    require(expected == set(files["sha256"]), "table manifest")
    for name, expected_hash in files["sha256"].items():
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected_hash, name)
    return tables, json.loads((folder / "summary.json").read_bytes()), files["history"]


def inputs(root, stats, history):
    root = Path(root)
    reg, allocation, selection, tie = [
        locked(root / f)
        for f in ("registration.json", "allocation.json", "selection.json", "ties/decisions.json")
    ]
    require(stats["study"] == reg["id"] == "peg-quartets-v1", "study")
    require(digest(reg) == stats["registration"] == allocation["registration"], "registration")
    require(
        digest(allocation) == stats["allocation"] == selection["allocation_sha256"], "allocation"
    )
    require(digest(selection) == stats["selection"] == tie["selection"], "selection")
    require(digest(tie) == stats["tie_record"], "tie check")
    require(
        selection["allocation_commit"] == history["quartet/allocation.json"]
        and tie["selection_commit"] == history["quartet/selection.json"],
        "publication",
    )
    receipt = selection["receipt"]
    require(
        receipt["registration"] == digest(reg)
        and allocation["search"] == receipt["search"] == stats["stages"]["search"]["seal"]
        and receipt["validation"] == stats["stages"]["validation"]["seal"],
        "stage seals",
    )
    plan = reg["plan"]
    require(
        plan["quartets"] == 12
        and plan["slots"] == 10
        and plan["founders"] == 3
        and plan["checkpoints"] == [5, 10]
        and reg["bootstrap_draws"] == 10000
        and reg["bootstrap_seed"] == 2026121703,
        "study design",
    )
    panels = plan["panels"][TASK]
    require([len(panels[k]) for k in STAGES] == [8, 20, 86], "panel sizes")
    ids = [v for panel in panels.values() for v in panel] + [r["seed"] for r in plan["groups"]]
    require(len(set(ids)) == len(ids) == 162, "disjoint seed sets")
    require(
        len(tie["groups"]) == len(selection["groups"]) == 12 and len(allocation["choices"]) == 48,
        "decisions",
    )
    return plan, allocation["choices"], selection, tie["groups"]


def by_job(rows, runs):
    output = defaultdict(list)
    for r in rows:
        key = r["job"]
        require(
            key in runs and all(r[k] == runs[key][k] for k in ("arm", "rep", "group")),
            "search identity",
        )
        output[key].append(r)
    require(set(output) == set(runs), "complete searches")
    return output


def total(rows, k):
    return sum(int(r[k] or 0) for r in rows)


def attempts(rows):
    return sum(r["outcome"] not in ("empty", "unattempted") for r in rows)


def solved(rows):
    return sum(r["outcome"] == "success" for r in rows)


def rank(rows):
    archive = {}
    for row in sorted(
        [r for r in rows if r["status"] == "evaluated"],
        key=lambda r: (
            -int(r["wins"]),
            -int(r["rank_arrivals"]),
            -int(r["progress"]),
            int(r["slot"]),
        ),
    ):
        archive.setdefault(row["behavior"], row["slot"])
    return list(archive.values())[:2]


def action(run, rows):
    """Founder slots ignore prior failures. Fresh searches never take a parent."""
    if len(rows) < 3 or run["arm"] == "fresh":
        return "initialize", ""
    if rows[-1]["status"] in ("failed", "invalid", "duplicate"):
        return "repair", rows[-1]["slot"]
    a = rank(rows)
    if not a:
        return "initialize", ""
    seed = run["seed"] + "/" + str(len(rows) + 1)
    return "mutate", random.Random(seed).choices(a, [2, 1][: len(a)])[0]


def check_slot(run, history, r, obs, layouts, first, demo):
    slot = len(history) + 1
    require(r["slot"] == str(slot) and [int(x["scene"]) for x in obs] == layouts, "proposal panel")
    require((r["operation"], r["parent"]) == action(run, history), "parent or operator")
    shared = slot <= 3 and not first
    origin = (
        "shared"
        if shared
        else ("oversize" if int(r["request_bytes"]) > 65536 else ("fixture" if demo else "live"))
    )
    require(r["origin"] == origin and bool(r["shared_from"]) == shared, "generation charge")
    require(
        (r["input"] == "") == (r["output"] == "")
        and (not r["output"] or 0 <= int(r["output"]) <= 4096),
        "usage",
    )
    if origin == "live" and r["input"]:
        require(r["model"] == "deepseek-flash" and int(r["input"]) >= 0, "model")
    require(
        all(x["slot"] == r["slot"] and x["policy"] == r["policy"] for x in obs), "proposal identity"
    )
    observed = [x for x in obs if x["outcome"] not in NOT_EXECUTED]
    require(
        attempts(obs) == int(r["attempts"]) and len(observed) == int(r["observed"]), "attempt count"
    )
    complete = len(observed) == len(layouts)
    status = r["status"]
    if complete:
        failed = all(x["outcome"] in FAULTS for x in obs)
        require(
            status == ("failed" if failed else "evaluated") and bool(r["policy"]), "eligibility"
        )
        require(
            int(r["wins"]) == solved(obs) and int(r["progress"]) == total(obs, "progress"), "rank"
        )
    else:
        require(
            status in ("invalid", "duplicate", "interrupted") and r["wins"] == "0", "failed slot"
        )
        require(attempts(obs) == 0 or status == "interrupted", "incomplete simulation")
    if status == "evaluated":
        arrivals = sum("1" in (x["arrival"], x["previous_arrival"]) for x in obs)
        require(
            int(r["arrivals"]) == arrivals and int(r["rank_arrivals"]) == total(obs, "arrival"),
            "arrival counts",
        )
    else:
        require(not r["arrivals"] and not r["rank_arrivals"], "unavailable founder")
    if r["allowed"] == "place":
        anchor = history[int(r["anchor"]) - 1]
        require(
            r["arm"] == "wrist"
            and int(r["extra_bytes"]) > 0
            and anchor["status"] in ("evaluated", "failed"),
            "placement note",
        )
    else:
        require(int(r["extra_bytes"]) == int(r["measurements"]) == 0, "unexpected placement note")
    history.append(r)
    elite = rank(history)
    leader = elite[0] if elite else ""
    require(
        r["leader"] == leader
        and bool(int(r["retained"])) == (str(slot) in elite)
        and r["best_wins"] == (history[int(leader) - 1]["wins"] if leader else "0"),
        "archive",
    )


def check_run(plan, run, slots, points, episodes, first, demo):
    panels = plan["panels"][TASK]
    trials = defaultdict(list)
    for e in episodes:
        stage = e["stage"]
        require(
            stage in STAGES and e["outcome"] in OUTCOMES and 0 <= int(e["steps"]) <= 100, "trial"
        )
        k = e["slot"] if stage == "search" else e["checkpoint"] if stage == "validation" else None
        trials[stage, k].append(e)
    require(
        len(slots) == plan["slots"]
        and len(points) == len(plan["checkpoints"])
        and len(trials) == len(slots) + len(points) + 1,
        "assigned positions",
    )
    history = []
    for r in slots:
        check_slot(run, history, r, trials["search", r["slot"]], panels["search"], first, demo)
        if r["allowed"] == "place":
            observed = trials["search", r["anchor"]]
            require(
                int(r["measurements"]) == sum(x["measurement"] == "measured" for x in observed),
                "measurement count",
            )
    require(
        all(int(run[k]) == total(slots, k) for k in ("input", "output", "attempts"))
        and int(run["unknown"]) == sum(not r["input"] for r in slots)
        and int(run["available"]) == sum(r["status"] == "evaluated" for r in slots)
        and run["search_best"] == slots[-1]["best_wins"],
        "search totals",
    )
    options = []
    for p, k in zip(points, plan["checkpoints"], strict=True):
        leader = slots[k - 1]["leader"]
        r = slots[int(leader) - 1] if leader else {}
        require(
            p["checkpoint"] == str(k)
            and p["slot"] == leader
            and p["policy"] == r.get("policy", "")
            and p["search_wins"] == r.get("wins", "0"),
            "checkpoint",
        )
        vals = trials["validation", str(k)]
        require(
            [int(e["scene"]) for e in vals] == panels["validation"]
            and all(
                e["slot"] == leader
                and e["policy"] == p["policy"]
                and (e["outcome"] == "empty") == (leader == "")
                for e in vals
            ),
            "validation order",
        )
        require(int(p["validation_wins"]) == solved(vals), "validation score")
        if leader and any(e["outcome"] != "interrupted" for e in vals):
            options.append((solved(vals), k, p))
    score, _, winner = max(options, default=(-1, 0, {}))
    require(
        score == int(run["score"])
        and int(run["selected_search_wins"]) == int(winner.get("search_wins", -1))
        and all(run[k] == winner.get(k, "") for k in ("slot", "policy", "checkpoint"))
        and [r["slot"] for r in slots if int(r["selected"])] == ([run["slot"]] if winner else [])
        and [r["checkpoint"] for r in points if int(r["selected"])]
        == ([run["checkpoint"]] if winner else []),
        "validation winner",
    )
    panel = trials["test", None]
    require(
        [int(e["scene"]) for e in panel] == panels["test"]
        and all(
            (e["outcome"] == "empty") == (not winner)
            and all(e[k] == run[k] for k in ("policy", "slot", "checkpoint"))
            for e in panel
        ),
        "assessment selection",
    )
    require(
        int(run["wins"]) == solved(panel)
        and int(run["interrupted"]) == sum(e["outcome"] == "interrupted" for e in panel),
        "test score",
    )
    return [int(e["outcome"] == "success") for e in panel]


def decision(group, slots, pair, row, lock):
    rep = group["repetition"]
    require(
        int(row["rep"]) == rep
        and int(row["seed"]) == group["seed"]
        and row["first"] == group["order"][0]
        and int(row["group"]) == group["block"],
        "founder assignment",
    )
    views = {}
    for arm, field in zip(ARMS, ("other_view", "choice"), strict=True):
        job = pair[arm]
        original = slots[job][:3]
        views[arm] = [
            {
                "request": r["request"],
                "generation": r["generation"],
                "policy": r["policy"] or None,
                "status": r["status"],
                "wins": int(r["wins"]),
                "arrivals": int(r["arrivals"]) if r["arrivals"] else None,
            }
            for r in original
        ]
        counts = [r["arrivals"] for r in views[arm]]
        require(
            counts == [int(v) if (v := row[f"{arm}_{j}"]) else None for j in (1, 2, 3)],
            "public panel",
        )
        choice = "wrist" if max((v or 0) for v in counts) >= 2 else "fresh"
        require(row[field] == choice, "founder rule")
        if lock:
            require(lock[field] == choice and lock["views"][arm] == views[arm], "allocation lock")
    for a, b in zip(views["fresh"], views["wrist"], strict=True):
        require(all(a[k] == b[k] for k in ("policy", "generation", "request")), "matched founders")
    require(int(row["different"]) == int(views["fresh"] != views["wrist"]), "founder discrepancy")


def accounting(stats, flat):
    expenses = stats["usage"]
    proposals = flat["slots"]
    live = [p for p in proposals if p["origin"] == "live"]
    episodes = flat["episodes"]
    done = [e for e in episodes if e["outcome"] not in NOT_EXECUTED]
    require(
        expenses["live_requests"] == len(live) <= 816
        and expenses["proposal_slots"] == len(proposals)
        and len(episodes) == expenses["assigned"]
        and expenses["episodes"] == len(done)
        and expenses["attempted"] == attempts(episodes)
        and expenses["unattempted"] == len(episodes) - attempts(episodes)
        and expenses["lost_attempts"] == attempts(episodes) - len(done)
        and expenses["actions"] == total(done, "steps")
        and expenses["native"] == solved(done),
        "costs",
    )
    require(expenses["statuses"] == dict(Counter(p["status"] for p in proposals)), "statuses")
    for origin in ("live", "shared", "oversize", "fixture"):
        require(
            expenses[origin + "_slots"] == sum(p["origin"] == origin for p in proposals), origin
        )
    for k in ("input", "output"):
        require(
            total(proposals, k) == expenses["attributed_" + k]
            and total(live, k) == expenses["live_" + k],
            "attributed and billed tokens",
        )
    require(
        sum(not r["input"] for r in proposals) == expenses["unknown_attributed"]
        and sum(not r["input"] for r in live) == expenses["unknown_live"]
        and total(live, "request_bytes") == expenses["live_request_bytes"],
        "billing limits",
    )
    resets = {}
    for e in done:
        ident = e["stage"], e["scene"]
        require(e["reset"] and e["reset"] == resets.setdefault(ident, e["reset"]), "matched reset")
    for stage in STAGES:
        counts = stats["stages"][stage]["counts"]
        obs = [r for r in episodes if r["stage"] == stage]
        require(
            len(obs) == expenses[stage]
            and counts.get("episodes", 0) == sum(e["outcome"] not in NOT_EXECUTED for e in obs)
            and counts.get("native", 0) == solved(obs)
            and counts.get("actions", 0) == total(obs, "steps")
            and stats["outcomes"][stage] == dict(Counter(e["outcome"] for e in obs)),
            "sealed counts",
        )


def reconstruct(plan, flat, stats, allocation=None, selection=None):
    n = plan["quartets"]
    runs = {r["job"]: r for r in flat["runs"]}
    require(
        len(runs) == len(flat["runs"]) == 8 * n
        and len(flat["choices"]) == len(plan["groups"]) == 4 * n,
        "search count",
    )
    slots, points, panels = (by_job(flat[k], runs) for k in ("slots", "checkpoints", "episodes"))
    outcomes = {}
    for i, (group, row) in enumerate(zip(plan["groups"], flat["choices"], strict=True), 1):
        require(
            group["repetition"] == i
            and group["block"] == 1 + (i - 1) // 4
            and set(group["order"]) == set(ARMS),
            "pair order",
        )
        pair = {arm: f"{TASK}/{group['seed']}/{arm}" for arm in ARMS}
        first = group["order"][0]
        decision(group, slots, pair, row, allocation[i - 1] if allocation else None)
        for arm, key in pair.items():
            r = runs[key]
            require(
                int(r["rep"]) == i
                and int(r["group"]) == group["block"]
                and int(r["seed"]) == group["seed"]
                and r["arm"] == arm
                and int(r["route"]) == int(row["choice"] == arm)
                and int(r["first"]) == int(first == arm),
                "branch identity",
            )
            require(
                all(x["shared_from"] == pair[first] for x in slots[key] if x["origin"] == "shared"),
                "cross-pair sharing",
            )
            outcomes[key] = check_run(
                plan, r, slots[key], points[key], panels[key], arm == first, selection is None
            )
            if selection:
                chosen = selection["receipt"]["programs"][key]
                require(
                    all(r[k] == ("" if v is None else str(v)) for k, v in chosen.items()),
                    "program receipt",
                )
    require(
        stats["different_choices"] == sum(c["choice"] != c["other_view"] for c in flat["choices"])
        and stats["different_execution_summaries"] == total(flat["choices"], "different")
        and stats["edited"] == sum(c["choice"] == "wrist" for c in flat["choices"]),
        "allocation totals",
    )
    accounting(stats, flat)
    order = sorted(runs, key=lambda j: (int(runs[j]["rep"]), ARMS.index(runs[j]["arm"])))
    return [runs[k] for k in order], [outcomes[k] for k in order]
