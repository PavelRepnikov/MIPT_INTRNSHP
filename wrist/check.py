"""Independently recover the pilot estimates, selection and costs from portable tables.

Only NumPy and SciPy are needed. No checkout history, collector, simulator or provider.
"""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import t as student

HERE = Path(__file__).resolve().parent
TASK = "PegInsertionSide-v1"
ARMS = ("phase", "wrist", "fresh")
PAIRS = ("wrist-phase", "wrist-fresh", "phase-fresh")
OUTCOMES = {
    "success",
    "truncated",
    "terminated",
    "step_limit",
    "empty",
    "interrupted",
    "invalid_action",
    "policy_error",
    "policy_timeout",
}


def require(condition, label):
    if not condition:
        raise ValueError(f"Mismatch in {label}")


def equal(x, y, label):
    require(np.shape(x) == np.shape(y) and np.allclose(x, y, atol=1e-9, rtol=0), label)


def load(path):
    record = json.loads(path.read_text())
    checksum = record.pop("checksum")
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    require(hashlib.sha256(raw).hexdigest() == checksum, path.name)
    return record, checksum


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def by_job(path, jobs):
    groups = defaultdict(list)
    for row in read(path):
        key = row["job"]
        require(key in jobs and (row["arm"], int(row["rep"])) == jobs[key], path.name)
        groups[key].append(row)
    require(set(groups) == set(jobs), f"{path.name} coverage")
    return groups


def optional(text):
    return int(text) if text else None


def panel(rows, scenes, slot):
    require([int(r["scene"]) for r in rows] == scenes, "scene order or coverage")
    for row in rows:
        require(optional(row["slot"]) == slot, "assigned slot")
        result = row["outcome"]
        require(result in OUTCOMES and (result == "empty") == (slot is None), "trial outcome")
        require(0 <= int(row["steps"]) <= 100, "episode steps")
        if result in ("empty", "interrupted"):
            require(int(row["steps"]) == 0, "missing episode steps")
    return [int(r["outcome"] == "success") for r in rows]


def assess(job, tables, panels, plan, frozen):
    """Choose between the two available checkpoints using only validation rows."""
    (run,) = tables["runs"][job]
    slots = tables["slots"][job]
    points = plan["checkpoints"]
    checks = tables["checkpoints"][job]
    require([int(c["checkpoint"]) for c in checks] == points, "checkpoint order")
    require([int(r["slot"]) for r in slots] == list(range(1, plan["slots"] + 1)), "slot order")
    records = tables["validation"][job]
    size = len(panels["validation"])
    require(len(records) == len(points) * size, "validation coverage")
    candidates, validation = [], []
    for i, (stop, c) in enumerate(zip(points, checks, strict=True)):
        leader = optional(c["slot"])
        require(leader is None or 1 <= leader <= stop, "leader chronology")
        source = slots[leader - 1] if leader else None
        if source:
            require(source["status"] == "evaluated" and source["policy"], "leader eligibility")
        require(int(c["search_wins"]) == (int(source["wins"]) if source else 0), "leader wins")
        require(int(c["charged"]) == stop * len(panels["search"]), "assigned budget")
        tokens = sum(int(s[k] or 0) for s in slots[:stop] for k in ("input", "output"))
        require(int(c["tokens"]) == tokens, "attributed tokens")
        rows = records[i * size : (i + 1) * size]
        require(all(int(r["checkpoint"]) == stop for r in rows), "validation checkpoint")
        scores = panel(rows, panels["validation"], leader)
        validation.append(scores)
        require(int(c["validation_wins"]) == sum(scores), "validation wins")
        if source and any(r["outcome"] != "interrupted" for r in rows):
            candidates.append((sum(scores), stop, leader, source["policy"]))
    wins, point, slot, policy = max(candidates, default=(0, None, None, None))
    selection = {"checkpoint": point, "slot": slot, "policy": policy}
    require(selection == frozen, "committed choice")
    for k, v in selection.items():
        require(run[k] == (str(v) if v is not None else ""), "selected program")
    for s in slots:
        require(s["selected"] == str(int(s["slot"]) == slot), "selected flag")
    for c in checks:
        require(c["selected"] == str(int(c["checkpoint"]) == point), "chosen checkpoint")
    require(wins == int(run["validation"]), "chosen validation wins")
    test = panel(tables["trials"][job], panels["test"], slot)
    require(len(test) == int(run["assigned"]) and sum(test) == int(run["wins"]), "test score")
    return test, validation


def history(tables, job, plan, model, demo):
    slots = tables["slots"][job]
    lineage = tables["lineage"][job]
    (run,) = tables["runs"][job]
    group = plan["groups"][int(run["rep"]) - 1]
    require(int(run["seed"]) == group["seed"], "seed")
    require(group["order"].index(run["arm"]) + 1 == int(run["order"]), "order")
    for s, link in zip(slots, lineage, strict=True):
        arm, slot = s["arm"], int(s["slot"])
        for field in ("slot", "request", "phase_request", "anchor", "added"):
            require(s[field] == link[field], "lineage")
        placement = s["allowed"] == "place"
        changed = placement and arm == "wrist"
        require(s["placement"] == str(placement) and s["added"] == str(changed), "intervention")
        require((s["request"] != s["phase_request"]) == changed, "stripped request")
        require(
            int(s["extra_bytes"]) > 0 if changed else int(s["extra_bytes"]) == 0, "request bytes"
        )
        require(
            0 <= int(s["wins"]) <= int(s["attempts"]) <= len(plan["panels"][TASK]["search"]),
            "attempts",
        )
        require(0 <= int(s["output"] or 0) <= 4096 and int(s["input"] or 0) >= 0, "tokens")
        require(bool(s["input"]) == bool(s["output"]), "missing usage")
        require(
            s["origin"] in (("fixture", "shared") if demo else ("live", "shared", "oversize")),
            "origin",
        )
        if s["origin"] == "oversize":
            require(int(link["request_bytes"]) > 65536, "oversize request")
        else:
            require(0 < int(link["request_bytes"]) <= 65536, "request cap")
        if s["origin"] == "live" and s["output"]:
            require(link["model"] == model, "model")
        if s["origin"] == "shared":
            other = link["shared_from"]
            require(other != job and other in tables["lineage"], "shared job")
            peer = tables["lineage"][other][slot - 1]
            require(peer["rep"] == s["rep"] and peer["arm"] != arm, "shared repetition")
            require(int(tables["runs"][other][0]["order"]) < int(run["order"]), "peer chronology")
            require(
                (peer["request"], peer["reply"]) == (s["request"], link["reply"]), "shared reply"
            )
            if slot > plan["founders"]:
                require({arm, peer["arm"]} == {"phase", "wrist"}, "no fresh sharing after founders")
                for a, b in zip(
                    lineage[: slot - 1], tables["lineage"][other][: slot - 1], strict=True
                ):
                    require(
                        all(a[k] == b[k] for k in ("request", "reply", "decision")), "shared prefix"
                    )
        else:
            require(not link["shared_from"], "attribution")
    return [(v["request"], v["reply"]) for v in lineage[: plan["founders"]]]


def accounting(tables, report, plan):
    usage = report["usage"]
    budget = plan["budget"]
    all_rows = [r for job in tables["slots"].values() for r in job]
    require(len(all_rows) == usage["proposal_slots"] == budget["proposal_slots"], "proposal count")
    for arm in ARMS:
        slots = [r for r in all_rows if r["arm"] == arm]
        trials = [r for job in tables["trials"].values() for r in job if r["arm"] == arm]
        results = report["methods"][arm]
        require(Counter(r["status"] for r in slots) == results["statuses"], "statuses")
        require(Counter(t["outcome"] for t in trials) == results["outcomes"], "outcomes")
        require(sum(int(s["extra_bytes"]) for s in slots) == results["added_bytes"], "bytes")
        require(sum(s["added"] == "True" for s in slots) == results["augmented"], "paragraphs")
        for name in ("input", "output"):
            require(sum(int(s[name] or 0) for s in slots) == results[name], "arm usage")
    live = [r for r in all_rows if r["origin"] == "live"]
    details = tables["lineage"]
    parts = [details[r["job"]][int(r["slot"]) - 1] for r in live]
    for origin in ("live", "shared", "fixture", "oversize"):
        require(
            sum(r["origin"] == origin for r in all_rows) == usage[origin + "_slots"], "reply count"
        )
    require(len(live) == usage["live_requests"] <= budget["live_call_cap"], "call budget")
    require(
        sum(int(p["request_bytes"]) for p in parts) == usage["live_request_bytes"], "paid bytes"
    )
    equal(sum(float(p["generation_s"] or 0) for p in parts), usage["live_seconds"], "paid seconds")
    for name, rows in (("live", live), ("attributed", all_rows)):
        for field in ("input", "output"):
            require(
                usage[f"{name}_{field}"] == sum(int(r[field] or 0) for r in rows), "total tokens"
            )
        require(usage["unknown_" + name] == sum(not r["input"] for r in rows), "unknown tokens")
    attempts = sum(int(r["attempts"]) for r in all_rows)
    for stage, name in (("validation", "validation"), ("test", "trials")):
        rows = [r for job in tables[name].values() for r in job]
        require(len(rows) == usage[stage] == budget[stage], "panel assignments")
        attempts += sum(r["outcome"] != "empty" for r in rows)
    require(
        usage["search"] == budget["search"] and usage["assigned"] == budget["episodes"], "assigned"
    )
    require(
        attempts == usage["attempted"] == usage["episodes"] + usage["lost_attempts"], "attempted"
    )
    require(usage["unattempted"] == budget["episodes"] - attempts, "unused")
    return attempts


def weights(lock):
    plan = lock["plan"]
    panels = plan["panels"][TASK]
    rng = np.random.default_rng(lock["bootstrap_seed"])
    sizes = [len(plan["groups"]), len(panels["validation"]), len(panels["test"])]
    return [rng.multinomial(n, [1 / n] * n, size=lock["bootstrap_draws"]) for n in sizes]


def scores(test, validation, points, draws):
    """Use integer totals before scaling. Trapezoids start at zero."""
    reps, valid, layouts = draws
    early, late = np.moveaxis(np.asarray(validation, dtype=int), 1, 0)
    test = np.asarray(test, dtype=int)
    wins = test.sum(axis=1)
    first, last = points

    def area(a, b):
        return (last * a + (last - first) * np.maximum(a, b)) / (2 * last * early.shape[1])

    def average(values):
        return np.sum(values * reps, axis=1) / len(wins)

    return {
        "test": (wins / test.shape[1], average(layouts @ test.T / test.shape[1])),
        "auc": (
            area(early.sum(axis=1), late.sum(axis=1)),
            average(area(valid @ early.T, valid @ late.T)),
        ),
        "any": ((wins >= 1).astype(int), None),
        "five": ((wins >= 5).astype(int), None),
    }


def check_estimate(data, difference, draws, crossed):
    n = len(difference)
    mean = difference.mean()
    fixed = np.ptp(difference) < 1e-12
    require(data["n"] == n and data["constant"] == bool(fixed), "replication count or variance")
    equal(data["blocks_pp"], difference, "paired differences")
    equal(data["effect_pp"], mean, "mean")
    require(data["wins"] == int(np.sum(difference > 1e-12)), "paired wins")
    require(data["losses"] == int(np.sum(difference < -1e-12)), "paired losses")
    require(data["ties"] == n - data["losses"] - data["wins"], "paired ties")
    loo = [np.delete(difference, i).mean() for i in range(n)] if n > 1 else []
    equal(data["leave_one_out_pp"], loo, "omitting each pair")
    bounds = [-100, 100]
    if not fixed:
        width = (
            student.isf(0.025, n - 1) * np.linalg.norm(difference - mean) / math.sqrt(n * (n - 1))
        )
        bounds = [max(-100, mean - width), min(100, mean + width)]
    equal(data["paired_95_pp"], bounds, "Student interval")
    radius = math.sqrt(20000 * math.log(40) / n)
    equal(
        data["hoeffding_95_pp"], [max(-100, mean - radius), min(100, mean + radius)], "range bound"
    )
    resampled = np.sum(draws * difference, axis=1) / n
    equal(data["bootstrap_95_pp"], np.quantile(resampled, [0.025, 0.975]), "paired bootstrap")
    require(("crossed_95_pp" in data) == (crossed is not None), "crossed metric")
    if crossed is not None:
        equal(data["crossed_95_pp"], np.quantile(crossed, [0.025, 0.975]), "crossed bootstrap")


def inference(lock, tests, validation, report):
    draws = weights(lock)
    values = {}
    for arm in ARMS:
        sample = np.asarray(tests[arm])
        stats = report["methods"][arm]
        require(stats["runs"] == len(sample) and stats["assigned"] == sample.size, "method counts")
        require(stats["wins"] == sample.sum(), "total wins")
        values[arm] = scores(sample, validation[arm], lock["plan"]["checkpoints"], draws)
        for key in ("any", "five"):
            require(stats[key] == sum(values[arm][key][0]), "yield")
    require(set(report["contrasts"]) == set(PAIRS), "contrast set")
    for pair in PAIRS:
        a, b = pair.split("-")
        results = report["contrasts"][pair]
        require(set(results) == set(values[a]), "endpoints")
        for key, estimate in results.items():
            first, ac = values[a][key]
            second, bc = values[b][key]
            crossed = None if ac is None else 100 * (ac - bc)
            check_estimate(estimate, 100 * (first - second), draws[0], crossed)


def verify(lock, checksum, selected, results, detail, *, demo=False):
    report = json.loads((results / "summary.json").read_text())
    plan = lock["plan"]
    panels = plan["panels"][TASK]
    require(report["registration"] == selected["registration"] == checksum, "registration")
    require(report["study"] == lock["id"], "study ID")
    for stage in ("search", "validation"):
        require(report["stages"][stage]["seal"] == selected[stage], "selection seal")
    jobs = {}
    for i, g in enumerate(plan["groups"], 1):
        require(g["repetition"] == i and sorted(g["order"]) == sorted(ARMS), "matching")
        for arm in g["order"]:
            jobs[f"{TASK}/{g['seed']}/{arm}"] = arm, i
    require(set(jobs) == set(selected["programs"]), "selection coverage")
    tables = {}
    for name in ("trials", "checkpoints", "runs", "slots", "validation", "lineage"):
        folder = detail if name in ("validation", "lineage") else results
        tables[name] = by_job(folder / f"{name}.csv", jobs)
    tests, val, founders = defaultdict(list), defaultdict(list), {}
    for key, (arm, rep) in jobs.items():
        choices = selected["programs"][key]
        scores, validation = assess(key, tables, panels, plan, choices)
        tests[arm].append(scores)
        val[arm].append(validation)
        initial = history(tables, key, plan, lock["model"], demo)
        require(founders.setdefault(rep, initial) == initial, "matched initial programs")
    work = accounting(tables, report, plan)
    inference(lock, tests, val, report)
    return {
        "jobs": len(jobs),
        "attempts": work,
        "requests": report["usage"]["live_requests"],
        "assessment": sum(np.size(x) for x in tests.values()),
        "primary_pp": report["contrasts"]["wrist-phase"]["test"]["effect_pp"],
    }


def check(root=HERE):
    lock, checksum = load(root / "registration.json")
    selected, _ = load(root / "selection.json")
    plan = lock["plan"]
    require(lock["id"] == plan["id"] == "peg-feedback-v1", "study")
    require((lock["bootstrap_seed"], lock["bootstrap_draws"]) == (2026121609, 10000), "resampling")
    require(len(plan["groups"]) == 40 and plan["checkpoints"] == [5, 10], "design")
    require(plan["founders"] == 3 and plan["slots"] == 10, "budgets")
    panels = plan["panels"][TASK]
    require([len(panels[k]) for k in ("search", "validation", "test")] == [8, 20, 45], "layouts")
    ids = (
        [g["seed"] for g in plan["groups"]]
        + [i for v in panels.values() for i in v]
        + plan["probe_layouts"]
    )
    require(len(set(ids)) == len(ids) == 145, "distinct seeds")
    for pair in PAIRS:
        a, b = pair.split("-")
        require(
            sum(g["order"].index(a) < g["order"].index(b) for g in plan["groups"]) == 20,
            "pair order",
        )
    return verify(lock, checksum, selected, root / "results", root / "detail" / "results")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HERE)
    args = parser.parse_args()
    print(json.dumps(check(args.root), indent=2))


if __name__ == "__main__":
    main()
