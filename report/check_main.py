"""Independently recover the registered contrasts from published assignment tables.

No call to the original estimator, panel scorer, selection function or simulator.
This checks the statistical release in a checkout without the raw journals.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import t as student

from benchmarks import splits
from evaluator import simulator as sim
from study import design, register, rehearsal

COMPARISONS = (
    ("clearance", "phase"),
    ("phase", "fresh"),
    ("clearance", "unrestricted"),
    ("clearance", "random"),
    ("clearance", "fresh"),
)


def require(condition, name):
    if not condition:
        raise ValueError(f"Mismatch in {name}")


def close(x, y, label):
    require(np.shape(x) == np.shape(y) and np.allclose(x, y, rtol=0.0, atol=1e-9), label)


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def _coverage(plan, folder, summary):
    searches = rows(folder / "searches.csv")
    proposals = rows(folder / "proposals.csv")
    panels = rows(folder / "panels.csv")
    jobs = list(design.jobs(plan))
    budget = plan["budget"]
    u = summary["usage"]
    require([j.key for j in jobs] == [s["job"] for s in searches], "search schedule")
    require(
        [(r["job"], int(r["slot"])) for r in proposals]
        == [(j.key, s) for j in jobs for s in range(1, plan["slots"] + 1)],
        "slot order",
    )
    require(Counter(r["status"] for r in proposals) == u["statuses"], "proposal disposition")
    origins = Counter(r["origin"] for r in proposals)
    for k in ("shared", "oversize", "fixture", "live"):
        require(origins[k] == u[f"{k}_slots"], "billed origin")
    live = [p for p in proposals if p["origin"] == "live"]
    for field in ("input", "output"):
        for prefix, items in (("live", live), ("attributed", proposals)):
            require(
                sum(int(p[f"{field}_tokens"] or 0) for p in items) == u[prefix + "_" + field],
                f"{prefix} {field} tokens",
            )
    require(sum(int(p["request_bytes"]) for p in live) == u["live_request_bytes"], "bytes")
    require(sum(not p["input_tokens"] for p in live) == u["unknown_live"], "unknown usage")
    close(sum(float(p["generation_s"] or 0) for p in live), u["live_seconds"], "request time")
    require(len(live) == u["live_requests"] <= budget["live_call_cap"], "call cap")
    require(len(panels) == budget["test"] + budget["validation"], "panel coverage")
    require(sum(int(r["steps"]) for r in panels + searches) == u["actions"], "all actions")
    require(u["state_hashes"] == u["actions"] + u["episodes"], "state hashes")
    require(
        u["episodes"] + u["lost_attempts"] + u["unattempted"] == budget["episodes"],
        "all assignments",
    )
    require(
        sum(int(r["simulator_calls"]) for r in proposals)
        + sum(r["outcome"] != "empty" for r in panels)
        == u["attempted"],
        "attempts",
    )
    return searches, panels


def _scores(plan, folder, summary):
    searches, panels = _coverage(plan, folder, summary)
    groups = defaultdict(list)
    for row in panels:
        groups[(row["job"], row["panel"], row["checkpoint"])].append(row)
    by_job = defaultdict(list)
    for r in rows(folder / "curves.csv"):
        by_job[r["job"]].append(r)
    outputs = defaultdict(dict)
    examples = {}
    for job, record in zip(design.jobs(plan), searches, strict=True):
        curves = by_job.pop(job.key)
        scenes = plan["panels"][job.task]
        require([int(r["checkpoint"]) for r in curves] == plan["checkpoints"], "checkpoint order")
        val = []
        eligible = []
        best = 0
        for row in curves:
            panel = groups.pop((job.key, "validation", row["checkpoint"]))
            require([int(t["scene"]) for t in panel] == scenes["validation"], "validation order")
            require(
                all(t["policy"] == row["policy"] and t["slot"] == row["slot"] for t in panel),
                "leader",
            )
            val.append([int(r["outcome"] == "success") for r in panel])
            wins = sum(val[-1])
            rate = wins / len(panel)
            best = max(best, rate)
            close(
                [rate, best],
                [float(row["validation_rate"]), float(row["best"])],
                "validation rates",
            )
            if row["policy"] and any(t["outcome"] != "interrupted" for t in panel):
                eligible.append((wins, int(row["checkpoint"]), row["policy"], row["slot"]))
        winner = max(eligible, default=(0, "", "", ""))
        require(
            (str(winner[1]), winner[2], winner[3])
            == (record["checkpoint"], record["policy"], record["slot"]),
            "selected program",
        )
        require(
            [v["policy"] for v in curves if int(v["selected"])]
            == ([record["policy"]] if eligible else []),
            "selected checkpoint",
        )
        panel = groups.pop((job.key, "test", record["checkpoint"]))
        require([int(t["scene"]) for t in panel] == scenes["test"], "test order")
        require(
            all(t["policy"] == winner[2] and t["slot"] == winner[3] for t in panel), "test program"
        )
        test = [int(t["outcome"] == "success") for t in panel]
        require(
            (sum(test), len(test)) == (int(record["wins"]), int(record["assigned"])), "test count"
        )
        close(
            [np.mean(test), area(*np.mean(val, axis=1), plan["checkpoints"])],
            [float(record["rate"]), float(record["auc"])],
            "per-search score",
        )
        outputs[(job.task, job.condition)][job.repetition] = (test, *val)
        if job.condition in ("phase", "clearance", "fresh"):
            for t in panel:
                if t["outcome"] in ("interrupted", "empty"):
                    continue
                label = "success" if t["outcome"] == "success" else "failure"
                examples.setdefault((job.task, job.condition, label), []).append(
                    (
                        job.repetition,
                        scenes["test"].index(int(t["scene"])),
                        {
                            "job": job.key,
                            "policy": t["policy"],
                            "scene": int(t["scene"]),
                            "outcome": t["outcome"],
                        },
                    )
                )
    require(not groups and not by_job, "extra table rows")
    for task, arms in summary["examples"].items():
        for arm, values in arms.items():
            for kind, actual in values.items():
                expected = min(examples.get((task, arm, kind), [(0, 0, None)]))[2]
                require(expected == actual, "prescribed video example")
    return outputs


def area(a, b, points):
    first, last = points
    return (first * a + (last - first) * (a + np.maximum(a, b))) / (2 * last)


def _counts(rng, n, labels=None):
    """Match the registered RNG stream, stratifying each kit draw by shape."""
    result = np.zeros((10000, n), dtype=int)
    indices = defaultdict(list)
    for i, group in enumerate([0] * n if labels is None else labels):
        indices[group].append(i)
    for group in sorted(indices):
        ids = indices[group]
        m = len(ids)
        result[:, ids] = rng.multinomial(m, [1 / m] * m, size=10000)
    require(np.all(result.sum(axis=1) == n), "resampling weights")
    return result


def _matrices(plan, scores, summary):
    from evaluator.kits import KIT_COUNT, catalog

    rng = np.random.default_rng(2026121411)
    n = Counter(g["task"] for g in plan["groups"])
    common = _counts(rng, n[sim.PEG])
    external = _counts(rng, n[sim.TOOLHANG])
    matrices = {}
    for task in design.TASKS:
        blocks = external if task == sim.TOOLHANG else common
        weights = {}
        for panel in ("validation", "test"):
            scenes = plan["panels"][task][panel]
            labels = None
            if task == sim.PROCEDURAL:
                boards = catalog()
                labels = [
                    boards[splits.kit_for_seed(seed, KIT_COUNT)]["obj_to_place"] for seed in scenes
                ]
            weights[panel] = _counts(rng, len(scenes), labels) / len(scenes)
        for method in design.METHODS:
            raw = scores[(task, method)]
            a, b, c = (np.array([raw[r][i] for r in range(1, n[task] + 1)]) for i in range(3))
            val = weights["validation"]
            simple = np.array(
                [a.mean(axis=1), area(b.mean(axis=1), c.mean(axis=1), plan["checkpoints"])]
            )
            m = summary["methods"][task][method]
            close(simple.mean(axis=1), [m["test_rate"], m["mean_auc"]], "method means")
            multi = (
                np.sum((weights["test"] @ a.T) * blocks, axis=1) / n[task],
                np.sum(area(val @ b.T, val @ c.T, plan["checkpoints"]) * blocks, axis=1) / n[task],
            )
            matrices[(task, method)] = (simple, np.array(multi))
    return common, external, matrices


def _verify_estimate(row, values, crossed, weights):
    n = len(values)
    avg = values.mean()
    spread = float(np.ptp(values))
    require(row["n"] == n and row["constant"] == (spread < 1e-12), "sample size or spread")
    close(avg, row["effect_pp"], "effect")
    close(values, row["blocks_pp"], "block effects")
    close(
        [sum(values > 1e-12), sum(abs(values) <= 1e-12), sum(values < -1e-12)],
        [row["wins"], row["ties"], row["losses"]],
        "paired signs",
    )
    loo = [np.delete(values, i).mean() for i in range(n)] if n > 1 else []
    close(loo, row["leave_one_out_pp"], "leave one out")
    bounds = [-100.0, 100.0]
    if n > 1 and spread >= 1e-12:
        bounds = np.clip(
            student.interval(0.95, n - 1, loc=avg, scale=values.std(ddof=1) / np.sqrt(n)), -100, 100
        )
    close(bounds, row["paired_95_pp"], "paired interval")
    close(
        np.clip(avg + np.array([-1, 1]) * np.sqrt(20_000 * np.log(40) / n), -100, 100),
        row["hoeffding_95_pp"],
        "bounded sensitivity",
    )
    close(
        np.quantile(
            np.average(values[None, :].repeat(len(weights), 0), axis=1, weights=weights),
            [0.025, 0.975],
        ),
        row["bootstrap_95_pp"],
        "paired bootstrap",
    )
    close(np.quantile(crossed, [0.025, 0.975]), row["crossed_95_pp"], "crossed bootstrap")


def verify(folder):
    summary = json.loads((folder / "summary.json").read_text())
    plan = rehearsal.plan() if summary["study"] == rehearsal.ID else logs_plan()
    require(plan["id"] == summary["study"], "study id")
    outputs = _scores(plan, folder, summary)
    common, external, matrices = _matrices(plan, outputs, summary)
    for key in ("ManiSkill", *design.TASKS):
        which = design.PRIMARY if key == "ManiSkill" else (key,)
        for a, b in COMPARISONS:
            observed = summary["contrasts"][key][f"{a}_minus_{b}"]
            for i, outcome in enumerate(("test", "auc")):
                raw, crossed = [
                    100
                    * np.mean([matrices[t, a][k][i] - matrices[t, b][k][i] for t in which], axis=0)
                    for k in (0, 1)
                ]
                _verify_estimate(
                    observed[outcome], raw, crossed, external if key == sim.TOOLHANG else common
                )
    return {
        "study": summary["study"],
        "searches": plan["budget"]["searches"],
        "assignments": plan["budget"]["episodes"],
        "checked_estimates": 40,
        "draws": 10000,
    }


def logs_plan():
    from search import logs

    return logs.read(register.LOCK)["plan"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables", type=Path)
    print(json.dumps(verify(parser.parse_args().tables), indent=2))
