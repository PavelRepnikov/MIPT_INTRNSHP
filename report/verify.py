"""Recompute the published searches and opening comparisons without a GPU or API."""

import csv
import json
from collections import Counter, defaultdict
from functools import cache
from statistics import mean

import numpy as np

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import analysis, config, paired
from search import logs, numeric, population, program
from search.repair import rules

from .build import DATA, STARTS

CONFIGS = DATA.parent / "configs"
COMPARISONS = {"peg": "clearance", "peg-adaptive": "adaptive"}


def check(ok, label):
    if not ok:
        raise ValueError(f"Inconsistent published {label}")


def _group(path, jobs):
    groups = defaultdict(list)
    with path.open(newline="") as stream:
        for r in csv.DictReader(stream):
            groups[f"{r['task']}/{r['seed']}/{r['method']}"].append(r)
    check(groups.keys() == jobs, path.name + " job keys")
    return groups


@cache
def _source(settings):
    generation = numeric.proposal(dict(settings))
    return sandbox.identifier(program.validate(generation["source"]).source)


def _trace(split, row, resets, seen):
    scene = int(row["scene"])
    for key in ("actions_hash", "reset_hash"):
        value = row[key]
        check(len(value) == 64 and not set(value) - set("0123456789abcdef"), key.replace("_", " "))
    check(resets.setdefault(scene, row["reset_hash"]) == row["reset_hash"], "reset")
    key = split, row["policy"], scene
    observed = row["outcome"], int(row["steps"]), row["actions_hash"]
    check(observed[0] in ("success", "truncated") and 0 < observed[1] <= 100, "native outcome")
    if split == "search":
        observed += tuple(
            row[k] for k in ("progress", "first_failure", "stable", "clearance", "ik_calls")
        )
    check(seen.setdefault(key, observed) == observed, "repeated actions or outcome")


def _search(cfg, slot, row, trials, resets, seen, gap):
    check([int(t["scene"]) for t in trials] == list(cfg.scenes), "search scenes")
    check(row["status"] == ("interrupted" if gap else "evaluated"), "proposal status")
    if gap:
        missing = trials[-1]
        check(
            gap["scene"] == int(missing["scene"]) and row["policy"] == gap["policy"],
            "interrupted assignment",
        )
    for t in trials:
        check(t["policy"] == row["policy"] and t["status"] == row["status"], "search source")
        if gap and t is missing:
            empty = (
                "outcome",
                "steps",
                "progress",
                "stable",
                "first_failure",
                "ik_calls",
                "clearance",
                "actions_hash",
                "reset_hash",
            )
            check(t["attempted"] == "1" and not any(t[k] for k in empty), "missing observation")
            continue
        check(t["attempted"] == "1" and t["stable"] in ("0", "1"), "search evidence")
        check(not t["first_failure"] or t["first_failure"] in numeric.VALUES, "first failure")
        _trace("search", t, resets, seen)
    wins = 0 if gap else sum(t["outcome"] == "success" for t in trials)
    check(wins == int(row["successes"]), "search wins")
    return {
        "slot": slot,
        "status": row["status"],
        "successes": wins,
        "progress": 0 if gap else sum(int(t["progress"]) for t in trials),
        "behavior": tuple((t["actions_hash"], t["outcome"]) for t in trials),
    }


def _review(decision, trials):
    failures = [r for r in trials if r["outcome"] != "success"]
    counts = Counter(r["first_failure"] for r in failures)
    for p in numeric.VALUES:
        check(counts[p] == int(decision[p + "_failures"]), "parent counts")
    check(counts[""] == int(decision["uncertain"]), "uncertain failures")
    check(sum(int(r["stable"]) for r in trials) == int(decision["stable_holds"]), "stable holds")
    check(sum(int(r["ik_calls"]) for r in trials) == int(decision["parent_ik_calls"]), "parent IK")
    placed = [r for r in failures if r["first_failure"] == "place"]
    checks = Counter(r["clearance"] or "unknown" for r in placed)
    check(checks == json.loads(decision["clearance_checks"]), "clearance checks")
    votes = sum(r["stable"] == "1" and r["clearance"] == "redirect" for r in placed)
    check(int(decision["votes"]) == votes, "votes")
    phase = next((p for p in numeric.VALUES if counts[p] >= 2), None)
    return phase, phase == "place" and votes >= 2 and 2 * votes > counts["place"]


def _proposals(cfg, tables, resets, seen, interruption):
    """Regenerate every numeric proposal from the allowed edit and seeded menu."""
    lineage, decisions = tables["lineage"], tables["decisions"]
    rows = {int(r["slot"]): r for r in lineage}
    changes = {int(d["slot"]): d for d in decisions}
    scenes = defaultdict(list)
    for t in tables["search"]:
        scenes[int(t["slot"])].append(t)
    check(scenes.keys() == rows.keys(), "search slots")
    check(len(rows) == len(lineage) == cfg.slots, "proposal count")
    check(set(rows) == set(range(1, cfg.slots + 1)), "slot sequence")
    check(len(changes) == len(decisions) and set(changes) == set(rows) - {1}, "edits")
    history = []
    best = 0
    for slot in sorted(rows):
        row = rows[slot]
        edit = None
        gap = interruption if interruption and interruption["slot"] == slot else None
        observed = _search(cfg, slot, row, scenes[slot], resets, seen, gap)
        check(row["start"] == cfg.peg_start, "start")
        best = max(best, observed["successes"] / len(cfg.scenes))
        check(
            float(row["best"]) == best and int(row["charged"]) == slot * len(cfg.scenes), "budget"
        )
        if slot > 1:
            decision = changes[slot]
            anchor = int(decision["parent"])
            check(1 <= anchor < slot and row["parent"] == str(anchor), "parent slot")
            operation, selected, _ = population.select(cfg, history)
            check(operation == "mutate" and anchor == selected["slot"], "archive parent")
            parent = rows[anchor]
            check(decision["policy"] == parent["policy"], "parent source")
            successes = int(parent["successes"])
            phase, flag = _review(decision, scenes[anchor])
            review = {"phase": phase, "redirect": flag}
            allowed = rules.allowed(cfg, review, slot, parent_successes=successes)
            coin = phase == "place" and rules.uses_coin(cfg.condition, successes)
            check(decision["phase"] == (phase or "") and decision["flagged"] == str(flag), "votes")
            check(decision["clearance"] == (rules.permission("clearance", review) or ""), "rule")
            check(decision["eligible"] == str(phase == "place"), "eligibility")
            check(
                decision["redirected"] == str(phase == "place" and allowed == "grasp"),
                "redirection",
            )
            check(decision["draw"] == (str(rules.random_draw(cfg, slot)) if coin else ""), "draw")
            check(row["allowed"] == decision["allowed"] == (allowed or ""), "permission")
            edit = {"allowed": allowed, "anchor": anchor}
        else:
            check(not any(row[k] for k in ("parent", "allowed", "changed")), "initialization")
        expected = numeric.parameters(cfg, history, edit)
        if edit:
            before = history[edit["anchor"] - 1]["parameters"]
            check([p for p in expected if before[p] != expected[p]] == [row["changed"]], "edit")
        recorded = {
            "perceive": int(row["hold_tick"]),
            "grasp": float(row["grip_fraction"]),
            "transport": int(row["settle_tick"]),
            "place": float(row["shortfall_fraction"]),
        }
        check(
            expected == recorded and _source(tuple(expected.items())) == row["policy"], "proposal"
        )
        history.append({**observed, "parameters": expected})
    return rows, history


def _panel(job, rows, split, checkpoint, leader, resets, seen):
    group = [r for r in rows if r["panel"] == split and int(r["checkpoint"]) == checkpoint]
    scenes = getattr(job, split)
    check(sorted(int(r["scene"]) for r in group) == sorted(scenes), "panel scenes")
    for row in group:
        check(
            row["program"] == leader["slot"] and row["policy"] == leader["policy"], "panel source"
        )
        check(row["panel_status"] == "evaluated", "panel status")
        check(int(row["score"]) == int(row["outcome"] == "success"), "native success")
        _trace(split, row, resets, seen)
    return sum(int(r["score"]) for r in group)


def _scores(job, slots, tables, resets, seen, interruption=None):
    cfg = job.config
    search, history = _proposals(cfg, tables, resets, seen, interruption)
    points, panels = tables["checkpoints"], tables["panels"]
    check(len(tables["runs"]) == 1, "summary row")
    summary = tables["runs"][0]
    check(sorted(int(p["checkpoint"]) for p in points) == slots, "checkpoint slots")
    check(len(panels) == len(points) * len(job.validation) + len(job.research), "panel length")
    expected = {
        "search": cfg.slots * len(cfg.scenes),
        "validation": len(slots) * len(job.validation),
        "research": len(job.research),
    }
    for phase, n in expected.items():
        check(int(summary["charged_" + phase]) == int(summary[phase + "_calls"]) == n, "charges")
    check(int(summary["proposals"]) == cfg.slots, "search budget")
    check(int(summary["interrupted"]) == int(interruption is not None), "interruption count")
    check(int(summary["research_episodes"]) == len(job.research), "research episodes")
    check(
        sum(int(r["steps"] or 0) for r in tables["search"] + panels) == int(summary["steps"]),
        "commands",
    )
    check(sum(int(r["ik_calls"] or 0) for r in tables["search"]) == int(summary["ik_calls"]), "IK")
    area = best = last = 0
    ranking = []
    for p in sorted(points, key=lambda x: int(x["checkpoint"])):
        step, leader = int(p["checkpoint"]), search[int(p["slot"])]
        check(int(p["slot"]) == population.archive(history[:step], cfg.elite_size)[0], "elite")
        check(
            float(p["search_rate"]) == float(search[step]["best"])
            and float(p["search_rate"]) == int(leader["successes"]) / len(cfg.scenes),
            "checkpoint search leader",
        )
        n = _panel(job, panels, "validation", step, leader, resets, seen)
        rate = n / len(job.validation)
        charged = step * len(cfg.scenes)
        check(int(p["actual"]) == charged and int(p["episodes"]) == len(job.validation), "calls")
        check(int(p["charged"]) == charged and int(p["successes"]) == n, "checkpoint counts")
        current = max(best, rate)
        check(float(p["best"]) == current and float(p["validation_rate"]) == rate, "validation")
        area += (best + current) * (charged - last) / 2
        best, last = current, charged
        ranking.append((-n, step, leader))
    _, step, leader = min(ranking)
    check(
        summary["policy"] == leader["policy"]
        and summary["program"] == leader["slot"]
        and int(summary["checkpoint"]) == step,
        "selection",
    )
    n = _panel(job, panels, "research", step, leader, resets, seen)
    values = {"validation_rate": best, "research_rate": n / len(job.research), "auc": area / last}
    check(int(summary["research_successes"]) == n and not int(summary["live_calls"]), "run totals")
    check(all(float(summary[k]) == v for k, v in values.items()), "metrics")
    return values


def _tables(data, name):
    plan = config.build(json.loads((CONFIGS / f"{name}.json").read_text()))
    keys = {j.key for j in plan.jobs}
    tables = {
        t: _group(data / f"{name}-{t}.csv", keys)
        for t in ("runs", "lineage", "checkpoints", "decisions", "panels", "search")
    }
    return plan, {j.key: {k: v[j.key] for k, v in tables.items()} for j in plan.jobs}


def forward_scores(data=DATA, *, interrupted, resets=None, seen=None):
    """Rebuild the original and technical forward runs separately, retaining the lost charge."""
    incident = logs.read(data / "peg-adaptive-interruption.json")
    root = data / "interrupted" if interrupted else data
    plan, tables = _tables(root, incident["experiment"])
    resets = {} if resets is None else resets
    seen = {} if seen is None else seen
    scores = []
    if interrupted:
        search = [t for group in tables.values() for t in group["search"]]
        stop = incident["completed"]
        check(
            [i for i, t in enumerate(search) if not t["outcome"]] == [stop]
            and incident["attempted"] == stop + 1,
            "interruption order",
        )
        check(sum(int(t["steps"]) for t in search[:stop]) == incident["commands"], "prefix")
    for job in plan.jobs:
        group = tables[job.key]
        gap = incident if interrupted and job.key == incident["job"] else None
        values = _scores(job, plan.spec["checkpoints"], group, resets, seen, gap)
        row = group["runs"][0]
        scores.append(
            {
                "key": job.key,
                **values,
                "selected_at": int(row["checkpoint"]),
                "program": row["policy"],
                "interrupted": int(row["interrupted"]),
            }
        )
    return scores


def recovery(data=DATA):
    """Reconstruct the effect of excluding the interrupted proposal from its archive."""
    incident = logs.read(data / "peg-adaptive-interruption.json")
    saved = logs.read(data / "peg-adaptive-recovery.json")
    seen, resets = {}, {}
    versions = []
    for label, interrupted in (("interrupted", True), ("verification", False)):
        scores = forward_scores(data, interrupted=interrupted, resets=resets, seen=seen)
        check(scores == saved[label], f"{label} selection")
        root = data / "interrupted" if interrupted else data
        _, tables = _tables(root, incident["experiment"])
        trials = {}
        for job, group in tables.items():
            for t in group["search"]:
                path = f"searches/{job}/slots/{int(t['slot']):04d}/{t['scene']}.json"
                trials[path] = t
            for t in group["panels"]:
                panel = t["checkpoint"] if t["panel"] == "validation" else "research"
                trials[f"panels/{job}/{panel}/{t['scene']}.json"] = t
        versions.append(trials)
    left, right = versions
    check(left.keys() == right.keys(), "recovery schedule")
    changed = sorted(k for k in left if left[k]["policy"] != right[k]["policy"])
    check(changed == saved["changed_descendants"], "changed descendants")
    shared = [v for k, v in left.items() if v["outcome"] and k not in changed]
    check(len(shared) == saved["exact_matches"], "matching trial count")
    actions = sum(int(t["steps"]) for t in shared)
    check(actions == saved["matched_actions"], "matching action count")
    check(actions + len(shared) == saved["matched_state_hashes"], "state hash count")
    check(saved["prefix_matched"] == incident["completed"], "prefix count")
    return {
        "charged": len(left),
        "recorded": len(shared) + len(changed),
        "changed_episodes": len(changed),
        "changed_selections": sum(
            a["program"] != b["program"]
            for a, b in zip(saved["interrupted"], saved["verification"], strict=True)
        ),
    }


def _sensitivity(panels, methods, seeds, focal):
    """Keep the two starts fixed and paired. Share each draw across methods and starts."""
    layouts = sorted(next(iter(panels.values())))
    if len(layouts) < 2 or any(sorted(row) != layouts for row in panels.values()):
        raise ValueError("Layout sensitivity needs identical scoring panels")
    values = {}
    for method in methods:
        values[method] = np.mean(
            [
                [[panels[start, seed, method][s] for s in layouts] for seed in seeds]
                for start in STARTS
            ],
            axis=0,
        )
    draws, random_seed = 10_000, 20261214
    rng = np.random.default_rng(random_seed)
    seed_ids = rng.integers(len(seeds), size=(draws, len(seeds)))
    scene_ids = rng.integers(len(layouts), size=(draws, len(layouts)))
    results = {}
    for method in methods:
        if method == focal:
            continue
        delta = values[focal] - values[method]
        # Each replicate samples a row list and a column list independently.
        # All rows in the replicate see the very same list of layouts.
        joint = delta[seed_ids[:, :, None], scene_ids[:, None, :]].mean(axis=(1, 2))
        results[method] = {
            "mean": float(delta.mean()),
            "by_layout": delta.mean(axis=0).tolist(),
            "leave_one_out": [
                float(np.delete(delta, i, axis=1).mean()) for i in range(len(layouts))
            ],
            "joint_percentiles": np.percentile(joint, [2.5, 97.5]).tolist(),
        }
    return {
        "layouts": layouts,
        "method": focal,
        "replicates": draws,
        "random_seed": random_seed,
        "differences": results,
    }


def verify(prefix="peg", focal="clearance", data=DATA, *, sensitivity=False):
    """Independently recover the per-seed scores, then repeat the declared bootstrap."""
    published = json.loads((data / f"{prefix}-paired.json").read_text())
    seen, resets, designs = {}, {}, {}
    panels = {}
    total = proposals = assignments = search_trials = 0
    for start in STARTS:
        name = f"{prefix}-{start}"
        plan, tables = _tables(data, name)
        spec = plan.spec
        scores = {}
        for job in plan.jobs:
            group = tables[job.key]
            scores[job.config.seed, job.method] = _scores(
                job, spec["checkpoints"], group, resets, seen
            )
            if sensitivity:
                panels[start, job.config.seed, job.method] = {
                    int(r["scene"]): int(r["score"])
                    for r in group["panels"]
                    if r["panel"] == "research"
                }
            total += 1
            proposals += len(group["lineage"])
            assignments += len(group["panels"])
            search_trials += len(group["search"])
        seeds = spec["seeds"]
        methods = spec["methods"]
        designs[name] = {
            m: {k: [scores[s, m][k] for s in seeds] for k in analysis.METRICS} for m in methods
        }
    combined = {
        m: {
            k: [mean(pair) for pair in zip(*(d[m][k] for d in designs.values()), strict=True)]
            for k in analysis.METRICS
        }
        for m in methods
    }
    expected = {
        "task": sim.PEG,
        "method": focal,
        "generator": numeric.OPERATOR,
        "seeds": seeds,
        "experiments": {n: paired._summarize(d, focal) for n, d in designs.items()},
        "overall": paired._summarize(combined, focal),
    }
    check(expected == published, "paired estimates")
    unique_search = sum(split == "search" for split, _, _ in seen)
    unique_panels = len(seen) - unique_search
    result = {
        "searches": total,
        "proposals": proposals,
        "search_trials": search_trials,
        "search_program_scene_pairs": unique_search,
        "panel_assignments": assignments,
        "panel_program_scene_pairs": unique_panels,
        "repeat_panel_assignments": assignments - unique_panels,
        "selected_programs": len({p for split, p, _ in seen if split == "research"}),
    }
    if sensitivity:
        detail = _sensitivity(panels, methods, seeds, focal)
        for control, estimate in detail["differences"].items():
            rate = expected["overall"]["differences"][control]["research_rate"]
            check(estimate["mean"] == rate["mean"], "layout contrast")
        result["sensitivity"] = detail
    return result


if __name__ == "__main__":
    from . import occlusions, opening

    results = {
        prefix: verify(prefix, focal, sensitivity=True) for prefix, focal in COMPARISONS.items()
    }
    results["forward_recovery"] = recovery()
    results["second_measurement"] = opening.observed(
        logs.read(DATA / "peg-reobserve-observed.json"), logs.read(DATA / "peg-reobserve.json")
    )
    results["lower_edge"] = occlusions.verify()
    print(json.dumps(results, indent=2))
