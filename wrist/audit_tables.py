"""Cross-check the diagnostic and compute analyses directly from public rows."""

import json
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb

from .check import ARMS, equal, load, read, require


def summary(path):
    return json.loads((path / "results" / "summary.json").read_text())


def allocate(rows, runs, arm, n):
    """Count assignments by expanding the polynomial of achievable win changes."""
    pairs = [r for r in rows if r["arm"] == arm]
    require([r["rep"] for r in pairs] == list(range(1, n + 1)), "continuation pairs")
    chosen, deltas = [], []
    for p in pairs:
        rep = p["rep"]
        used = max((x or 0) for x in p["edit_arrivals"]) >= 2
        require(p["choice"] == (arm if used else "fresh"), "founder decision")
        chosen.append(used)
        deltas.append(int(runs[rep, arm]["wins"]) - int(runs[rep, "fresh"]["wins"]))
    k = sum(chosen)
    base = sum(int(runs[i, "fresh"]["wins"]) for i in range(1, n + 1))
    value = sum(v for v, flag in zip(deltas, chosen, strict=True) if flag)
    poly = [Counter() for _ in range(k + 1)]
    poly[0][0] = 1
    for v in deltas:
        for i in range(k, 0, -1):
            poly[i].update({a + v: count for a, count in poly[i - 1].items()})
    return {
        "edits": k,
        "rule": base + value,
        "random": base + sum(deltas) * k / n,
        "below": sum(count for a, count in poly[k].items() if a < value),
        "tied": poly[k][value],
        "above": sum(count for a, count in poly[k].items() if a > value),
        "allocations": comb(n, k),
    }


def tier(scores, k):
    """Condition instead on how many of the tied winners are included."""
    n = len(scores)
    p = {}
    for value in set(scores):
        worse = sum(s < value for s in scores)
        same = scores.count(value)
        p[value] = sum(
            Fraction(comb(same - 1, t - 1) * comb(worse, k - t), t * comb(n, k))
            for t in range(1, min(same, k) + 1)
        )
    result = [p[v] for v in scores]
    require(sum(result) == 1, "subset probabilities")
    return result


def pooled(root, runs, performance):
    values = load(root / "pooling" / "weights.json")[0]["rows"]
    info = summary(root / "pooling")
    for arm in ARMS:
        group = [r for r in values if r["arm"] == arm]
        scores, wins = [], []
        require([r["rep"] for r in group] == list(range(1, 41)), "pooled coverage")
        for r in group:
            run = runs[r["rep"], arm]
            require(
                run["job"] == r["job"] and run["policy"] == (r["policy"] or ""), "pooled selection"
            )
            scores.append(int(run["validation"]) if run["slot"] else -1)
            require(r["score"] == scores[-1], "ranking score")
            wins.append(performance[run["job"]])
        for k, r in zip((1, 2, 4, 8), info[arm]["budgets"], strict=True):
            probs = tier(scores, k)
            require(probs == [Fraction(t[f"weight_{k}"]) for t in group], "locked weights")
            equal(
                r["rate"],
                float(sum(w * p for w, p in zip(wins, probs, strict=True)) * 100 / 32),
                "pooled success",
            )
            for name, threshold in (("one", 1), ("five", 5)):
                chosen = sum(p for p, w in zip(probs, wins, strict=True) if w >= threshold)
                available = 1 - comb(sum(w < threshold for w in wins), k) / comb(len(wins), k)
                equal(r["chosen_" + name], float(chosen), "picked")
                equal(r["available_" + name], available, "available")


def deployments(root, schedule, scenes):
    directory = root / "archive" / "results"
    items = read(directory / "trials.csv")
    trials = {(r["policy"], int(r["scene"])): r for r in items}
    require(len(items) == len(trials), "duplicate diagnostic layout")
    require(set(trials) == {(p, s) for p in schedule for s in scenes}, "diagnostic coverage")
    for (p, _), r in trials.items():
        outcome = r["outcome"]
        require(
            r["native"] == str(outcome == "success")
            and r["fault"] == str(outcome in ("policy_timeout", "invalid_action", "policy_error"))
            and r["lost"] == str(outcome == "interrupted")
            and r["reused"] == str(schedule[p]),
            "diagnostic trial flags",
        )
    prior = root / "probe" / "results" / "trials.csv"
    reused = read(prior) if prior.exists() else []
    require(len(reused) == sum(schedule.values()) * len(scenes), "removal reuse count")
    for r in reused:
        key = r["policy"], int(r["scene"])
        require({**r, "reused": "True"} == trials[key], "reused outcome")
    return trials


def recovery(row, trials, scenes):
    full, hidden = row["full"], row["hide_peg"]
    if row["status"] == "absent":
        require(not hidden and int(row["calls"]) == 0, "absent call")
        hidden = full
    elif row["status"] == "probe":
        require(hidden and hidden != full and int(row["calls"]) > 0, "masked policy")
    else:
        require(row["status"] == "unsupported" and not hidden, "unsupported rewrite")
    scores = []
    for policy, name in ((full, "full"), (hidden, "hidden")):
        if not policy:
            continue
        values = [trials[policy, s]["outcome"] == "success" for s in scenes]
        require(sum(values) == int(row[name + "_native"]), "diagnostic native wins")
        scores.append(values)
    if hidden:
        x, y = scores
        positive = sum(a and not b for a, b in zip(x, y, strict=True))
        negative = sum(b and not a for a, b in zip(x, y, strict=True))
        require(
            [positive, negative, positive - negative]
            == [int(row[k]) for k in ("full_only", "hidden_only", "net")],
            "matched wins and losses",
        )
        require(row["useful"] == str(positive > negative), "camera benefit")
    else:
        require(row["net"] == "" and row["useful"] == "False", "unknown benefit")
    return sum(scores[0])


def verify(root):
    alloc = root / "allocation"
    choices = load(alloc / "choices.json")[0]["choices"]
    runs = {(int(r["rep"]), r["arm"]): r for r in read(root / "results" / "runs.csv")}
    for arm in ("phase", "wrist"):
        stats = summary(alloc)[arm]["primary"]
        counts = allocate(choices, runs, arm, 40)
        for k, x in counts.items():
            equal(
                x, stats["wins"][k] if k in ("rule", "random") else stats[k], "founder allocation"
            )
        equal(
            stats["effect_pp"], (counts["rule"] - counts["random"]) * 100 / 1800, "founder effect"
        )

    archive, probe = root / "archive", root / "probe"
    lock = load(root / "registration.json")[0]
    scenes = lock["plan"]["probe_layouts"]
    schedule = {}
    for path in (probe, archive):
        plan = load(path / "plan.json")[0]
        require(plan["scenes"] == scenes and plan["requests"] == 0, "diagnostic plan")
        require(plan["episodes"] == len(plan["schedule"]) * len(scenes), "diagnostic budget")
        for v in plan["schedule"]:
            source = v["policy"]
            require(source not in schedule, "repeated assignment")
            schedule[source] = path == probe
    trials = deployments(root, schedule, scenes)
    frozen = load(archive / "catalogue.json")[0]["programs"]
    evaluated = {
        (r["job"], int(r["slot"])): r["policy"]
        for r in read(root / "results" / "slots.csv")
        if r["status"] == "evaluated"
    }
    require({(p["job"], p["slot"]): p["full"] for p in frozen} == evaluated, "catalogue")
    file = archive / "results" / "programs.csv"
    rows = read(file) if file.exists() else []
    records = defaultdict(list)
    by_slot = {}
    for row, p in zip(rows, frozen, strict=True):
        job, slot = p["job"], p["slot"]
        require(
            all(row[k] == ("" if v is None else str(v)) for k, v in p.items()), "archive identity"
        )
        by_slot[job, slot] = recovery(row, trials, scenes)
        records[job].append(row)
    require(set(by_slot) == set(evaluated), "eligible rows")
    full, measured = summary(archive)["methods"], summary(probe)["methods"]
    performance = {}
    for arm in ARMS:
        counts = Counter()
        for i in range(1, 41):
            run = runs[i, arm]
            job, slot = run["job"], int(run["slot"] or 0)
            performance[job] = by_slot[job, slot] if slot else 0
            items = records[job]
            for label, subset in (
                ("founder", [r for r in items if int(r["slot"]) <= 3]),
                ("archive", items),
                ("leader", [r for r in items if r["candidate"] == "True"]),
                ("selected", [r for r in items if int(r["slot"]) == slot]),
            ):
                counts[label + "_one"] += any(int(r["full_native"]) >= 1 for r in subset)
                counts[label + "_five"] += any(int(r["full_native"]) >= 5 for r in subset)
                counts[label + "_useful"] += any(int(r["net"] or 0) > 0 for r in subset)
        require(all(full[arm]["counts"][k] == v for k, v in counts.items()), "archive yield")
        require(measured[arm]["positive"] == counts["selected_useful"], "selected camera use")
    pooled(root, runs, performance)
    return {
        "programs": len(frozen),
        "diagnostic_assignments": len(trials),
        "reused": sum(schedule.values()) * 32,
    }
