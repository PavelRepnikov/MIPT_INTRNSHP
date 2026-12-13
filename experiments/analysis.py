"""Descriptive development results. Resample complete paired searches, never episodes."""

from collections import Counter
from statistics import mean

import numpy as np

from evaluator import simulator as sim
from search import logs, variation
from search.repair import rules


def _mutations(cfg, history):
    decisions = []
    for row in history:
        if row["operation"] != "mutate" or "edit" not in row:
            continue
        edit = row["edit"]
        parent = history[edit["anchor"] - 1]
        evidence = edit["evidence"]
        eligible = evidence["phase"] == "place"
        counts, driver, objects = Counter(), Counter(), Counter()
        stable = 0
        for trial in parent["trials"]:
            diagnosis = trial["feedback"]["diagnosis"]
            driver.update(diagnosis.get("driver_steps", {}))
            objects[diagnosis.get("object", "unknown")] += 1
            stable += bool(diagnosis.get("stable"))
            if diagnosis["first"] == "place":
                counts[diagnosis.get("clearance", {}).get("result", "unknown")] += 1
        decisions.append(
            {
                "slot": row["slot"],
                "parent": parent["slot"],
                "policy": parent["policy"],
                "phase": evidence["phase"],
                "eligible": eligible,
                "flagged": evidence["redirect"],
                "allowed": edit["allowed"],
                "redirected": eligible and edit["allowed"] == "grasp",
                "draw": rules.random_draw(cfg, row["slot"])
                if eligible and rules.uses_coin(cfg.condition, parent["successes"])
                else None,
                "clearance": rules.permission("clearance", evidence),
                "votes": evidence["grasp_votes"],
                "uncertain": evidence["uncertain"],
                "failures": evidence["first_failures"],
                "stable_holds": stable,
                "parent_ik_calls": sum(t["ik_calls"] for t in parent["trials"]),
                "parent_geometry_s": sum(t["geometry_s"] for t in parent["trials"]),
                "checks": dict(counts),
                "driver_steps": dict(driver),
                "objects": dict(objects),
            }
        )
    return decisions


def _variant(cfg, row):
    """Keep the per-scene outcomes together for comparison with the same numeric variant."""
    completed = row["status"] == "evaluated"
    feedback = [t["feedback"] for t in row["trials"]]
    return {
        **variation.settings(cfg.variation, row["slot"]),
        "slot": row["slot"],
        "policy": row.get("policy"),
        "status": row["status"],
        "episodes": len(cfg.scenes),
        "successes": row["successes"],
        "solved": [
            t["seed"] for t in row["trials"] if completed and t["feedback"]["outcome"] == "success"
        ],
        "carried": sum("carry" in f["events"] for f in feedback),
        "reached": sum("place" in f["diagnosis"]["reached"] for f in feedback),
        "stable_failures": sum(bool(f["diagnosis"].get("stable")) for f in feedback),
    }


def _sweep(jobs):
    solved = {
        j["method"]: {(v["slot"], s) for v in j["variants"] for s in v["solved"]} for j in jobs
    }
    reference, treatment = variation.pair(solved)
    before, after = solved[reference], solved[treatment]
    total = sum(v["episodes"] for v in jobs[0]["variants"])
    return {
        "pairs": total,
        reference: len(before),
        treatment: len(after),
        "wins": len(after - before),
        "losses": len(before - after),
        "both": len(before & after),
        "neither": total - len(before | after),
        "difference": (len(after) - len(before)) / total,
    }


def _lineage(cfg, history):
    best = 0
    for row in history:
        edit = row.get("edit", {})
        rate = row["successes"] / len(cfg.scenes) if row["status"] == "evaluated" else 0
        best = max(best, rate)
        yield {
            "start": cfg.peg_start,
            "task": cfg.task,
            "method": cfg.condition,
            "seed": cfg.seed,
            "slot": row["slot"],
            "parent": edit.get("anchor"),
            "allowed": edit.get("allowed"),
            "changed": ",".join(row.get("changed", ())),
            "status": row["status"],
            "policy": row.get("policy"),
            "hold_tick": row["parameters"]["perceive"],
            "grip_fraction": row["parameters"]["grasp"],
            "settle_tick": row["parameters"]["transport"],
            "shortfall_fraction": row["parameters"]["place"],
            "charged": len(cfg.scenes) * row["slot"],
            "successes": row["successes"],
            "best": best,
        }


def metrics(root, job, state, result):
    cfg = job.config
    history = state["history"]
    search = root / "searches" / job.key
    events, failures, reasons, models = Counter(), Counter(), Counter(), Counter()
    fingerprints = {}
    stable = 0
    for row in history:
        path = logs.folder(search, row["slot"])
        generation = logs.read(path / "response.json")["generation"]
        if generation:
            models[generation["model"]] += 1
        for trial in row["trials"]:
            entry = logs.read(path / f"{trial['seed']}.json")
            events.update(entry["episode"]["milestones"].keys())
            fingerprints[str(trial["seed"])] = trial["reset"]
            feedback = trial["feedback"]
            d = feedback.get("diagnosis", {})
            stable += bool(d.get("stable"))
            if feedback["outcome"] != "success":
                failures[d.get("first") or "unclassified"] += 1
                reasons[d.get("reason", feedback["outcome"])] += 1
    best, last, area = 0, 0, 0
    for point in result["curve"]:
        current = max(best, point["validation"]["rate"])
        area += (best + current) * (point["charged"] - last) / 2
        point["best"] = best = current
        last = point["charged"]

    panels = [p["validation"] for p in result["curve"]] + [result["research"]]
    for panel in panels:
        for t in panel["trials"]:
            fingerprints[str(t["seed"])] = t["reset"]
    # Preserve the scores per scene, including policy failures. The full episode
    # journals stay in the individual search and scoring folders.
    s = state["summary"]
    live = [r for r in history if r.get("origin") == "live"]
    interrupted = sum(r["status"] == "interrupted" for r in history + panels)
    usage = {
        "proposals": len(history),
        "charged_search": s["charged_scenes"],
        "charged_validation": sum(p["episodes"] for p in panels[:-1]),
        "charged_research": panels[-1]["episodes"],
        "search_calls": s["simulator_calls"],
        "validation_calls": sum(p["simulator_calls"] for p in panels[:-1]),
        "research_calls": panels[-1]["simulator_calls"],
        "steps": s["steps"] + sum(t["feedback"]["steps"] for p in panels for t in p["trials"]),
        "live_calls": len(live),
        "unknown_usage": s["unknown_usage"],
        "live_input_tokens": s.get("live_input_tokens", 0),
        "live_output_tokens": s.get("live_output_tokens", 0),
        "input_tokens": s["input_tokens"],
        "output_tokens": s["output_tokens"],
        "shared": sum(r.get("origin") == "shared" for r in history),
        "invalid": sum(r["status"] == "invalid" for r in history),
        "duplicates": sum(r["status"] == "duplicate" for r in history),
        "interrupted": interrupted,
        "recovered": s.get("recovered", 0),
        "lost": s.get("lost", 0),
        "geometry_s": s.get("geometry_s", 0),
        "ik_calls": s.get("ik_calls", 0),
        "search_s": state["elapsed_s"],
        "scoring_episode_s": sum(t["elapsed_s"] for p in panels for t in p["trials"]),
    }
    result.update(
        usage=usage,
        auc=area / last,
        validation_rate=best,
        research_rate=result["research"]["rate"],
        milestones=dict(events),
        failures=dict(failures),
        reasons=dict(reasons),
        stable_holds=stable,
        models=dict(models),
        decisions=_mutations(cfg, history),
        resets=fingerprints,
        founders=[r.get("policy") for r in history[: cfg.founders]],
        statuses=[r["status"] for r in history],
    )
    if cfg.variation:
        result["founders"] = [variation.PARENT]
        result["variants"] = [_variant(cfg, row) for row in history]
    if cfg.peg_start:
        result["lineage"] = list(_lineage(cfg, history))
    return result


def estimate(values):
    """Fixed-seed percentile interval on the list of rates or paired differences."""
    n = len(values)
    result = {"mean": mean(values), "n": n, "values": values, "ci95": None}
    if n > 1:
        draws = np.random.default_rng(20261213).choice(values, size=(10000, n))
        result["ci95"] = np.percentile(draws.mean(axis=1), [2.5, 97.5]).tolist()
    return result


def _opportunities(group):
    decisions = [d for job in group for d in job["decisions"]]
    eligible = [d for d in decisions if d["eligible"]]
    flagged = [d for d in eligible if d["flagged"]]
    redirected = sum(d["redirected"] for d in eligible)
    distinct = {d["policy"] for d in eligible}
    return {
        "mutations": len(decisions),
        "eligible": len(eligible),
        "flagged": len(flagged),
        "redirected": redirected,
        "eligible_searches": sum(any(d["eligible"] for d in j["decisions"]) for j in group),
        "flagged_searches": sum(any(d["flagged"] for d in j["decisions"]) for j in group),
        "unique_eligible": len(distinct),
        "unique_flagged": len({d["policy"] for d in flagged}),
        "unique_unflagged": len({d["policy"] for d in eligible if not d["flagged"]}),
        "flag_rate": len(flagged) / len(eligible) if eligible else None,
        "redirect_rate": redirected / len(eligible) if eligible else None,
        "proposals_per_eligible_parent": sum(j["usage"]["proposals"] for j in group) / len(distinct)
        if distinct
        else None,
        "search_slots_per_eligible_parent": sum(j["usage"]["charged_search"] for j in group)
        / len(distinct)
        if distinct
        else None,
    }


METRICS = ("research_rate", "validation_rate", "auc")


def _paired(group, reference):
    return {
        metric: estimate([j[metric] - b[metric] for j, b in zip(group, reference, strict=True)])
        for metric in METRICS
    }


def _aggregate(spec, jobs):
    tasks = {}
    runs = {j["key"]: j for j in jobs}
    for task in spec["tasks"]:
        by_method = {
            method: [runs[f"{task}/{seed}/{method}"] for seed in spec["seeds"]]
            for method in spec["methods"]
        }
        baseline = by_method[spec["baseline"]]
        tasks[task] = {}
        for method, group in by_method.items():
            row = {metric: estimate([j[metric] for j in group]) for metric in METRICS}
            row["opportunities"] = _opportunities(group)
            if method != spec["baseline"]:
                row["paired"] = _paired(group, baseline)
            if method == "clearance":
                row["controls"] = {
                    name: _paired(group, by_method[name])
                    for name in ("phase", "unrestricted", "random")
                    if name in by_method and name != spec["baseline"]
                }
            tasks[task][method] = row
    return tasks


def aggregate(plan, jobs):
    usage = {k: sum(job["usage"][k] for job in jobs) for k in jobs[0]["usage"]}
    for kind in ("search", "validation", "research"):
        if usage["charged_" + kind] != plan.budget["episode_slots"][kind]:
            raise ValueError(f"{kind} accounting does not match the plan")
    if (
        usage["live_calls"] > plan.budget["live_calls"]
        or usage["live_output_tokens"] > plan.budget["completion_tokens"]
    ):
        raise ValueError("Live usage exceeds the frozen budget")
    stats = _aggregate(plan.spec, jobs)
    pair = {}
    if sim.PEG in stats and sim.PROCEDURAL in stats:
        for method, data in stats[sim.PEG].items():
            if "paired" in data:
                kit = stats[sim.PROCEDURAL][method]
                pair[method] = {
                    metric: estimate(
                        [
                            (a + b) / 2
                            for a, b in zip(
                                data["paired"][metric]["values"],
                                kit["paired"][metric]["values"],
                                strict=True,
                            )
                        ]
                    )
                    for metric in METRICS
                }
    result = {"usage": usage, "statistics": stats, "maniskill_paired": pair}
    if plan.jobs[0].config.variation:
        result["sweep"] = _sweep(jobs)
    return result
