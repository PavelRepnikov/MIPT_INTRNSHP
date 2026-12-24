"""Descriptive decomposition after the last stage is sealed.

Read-only. No simulator or model is opened here. The registered comparison is
exported separately by study.tables. These summaries diagnose opportunity,
implementation and selection rather than redefining any contrast.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from collection import amendment
from evaluator import simulator as sim
from search import engine, evaluation, logs, population
from search.repair import rules
from study import analysis, design, register, tables, workflow
from study.rollouts import LOST

MILESTONES = {
    sim.PEG: ("near", "grasped", "lifted", "entered"),
    sim.PROCEDURAL: ("near", "grasped", "lifted", "at_slot", "aligned"),
    sim.TOOLHANG: (
        "frame_near",
        "frame_grasped",
        "frame_lifted",
        "assembled",
        "lost_assembly",
        "tool_grasped",
        "tool_lifted",
        "hanging",
    ),
}


def _csv(path, rows):
    if not rows:
        raise ValueError(f"No data for {path.name}")
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _json(path, values):
    with path.open("x") as stream:
        json.dump(values, stream, indent=2, allow_nan=False)
        stream.write("\n")


def lineage(rows, selected):
    """Trace proposal ancestry. A repair keeps the attempted edit in the history."""
    chain = []
    while selected is not None:
        if not 1 <= selected <= len(rows) or (chain and selected >= chain[-1]):
            raise ValueError("Noncausal proposal path")
        chain.append(selected)
        selected = rows[selected - 1]["parent"]
    return chain[::-1]


def _pick(rows, job, val, test):
    early, late = val["curve"]
    selection = test["slot"]
    chain = lineage(rows, selection)
    founders = rows[: design.FOUNDERS]
    base = population.archive(founders, 1, rank_arrivals=job.rank_arrivals)
    before = rows[base[0] - 1] if base else None
    final = rows[late["slot"] - 1] if late["slot"] else None
    choice = rows[selection - 1] if chain else None
    if not choice:
        origin = "empty"
    elif selection <= design.FOUNDERS:
        origin = "founder"
    elif choice["operation"] == "initialize":
        origin = "new_sample"
    else:
        origin = choice["operation"]
    available = [
        v["policy"] is not None and any(t["outcome"] != "interrupted" for t in v["trials"])
        for v in (early, late)
    ]
    if not all(available):
        kind = "unavailable"
    elif early["policy"] == late["policy"]:
        kind = "same_program"
    elif early["wins"] == late["wins"]:
        kind = "positive_tie" if late["wins"] else "zero_tie"
    else:
        kind = "later_wins" if late["wins"] > early["wins"] else "earlier_wins"
    summary = {
        "job": job.key,
        "founder_slot": before["slot"] if before else None,
        "founder_wins": before["successes"] if before else 0,
        "final_search_wins": final["successes"] if final else 0,
        "first_validation": early["wins"],
        "last_validation": late["wins"],
        "comparison": kind,
        "checkpoint": test["checkpoint"],
        "selected_slot": selection,
        "origin": origin,
        "lineage": " ".join(map(str, chain)),
        "root_slot": chain[0] if chain else None,
        "has_mutation": any(rows[s - 1]["operation"] == "mutate" for s in chain),
        "has_repair": any(rows[s - 1]["operation"] == "repair" for s in chain),
        "chosen_search_wins": choice["successes"] if choice else 0,
        "chosen_validation_wins": next(
            (v["wins"] for v in (early, late) if v["checkpoint"] == test["checkpoint"]), 0
        ),
        "test_wins": test["wins"],
        "test_assigned": len(test["trials"]),
    }
    return summary, chain


def _opportunities(job, rows, chain):
    """Keep proposals that never became a parent, including the final slot."""
    used = Counter(r["edit"]["anchor"] for r in rows if r["operation"] == "mutate" and "edit" in r)
    for row in rows:
        if row["status"] != "evaluated":
            continue
        ev = rules.review(row["trials"])
        place = ev["first_failures"]["place"]
        yield {
            "job": job.key,
            "slot": row["slot"],
            "policy": row["policy"],
            "last": row["slot"] == len(rows),
            "times_used_as_parent": used[row["slot"]],
            "in_lineage": row["slot"] in chain,
            "target": ev["phase"],
            "uncertain": ev["uncertain"],
            "arrivals": ev["reached"]["place"],
            "first_place": place,
            "votes": ev["grasp_votes"],
            "earlier_veto": place >= 2 and ev["phase"] != "place",
            "eligible": ev["phase"] == "place",
            "flag": ev["redirect"],
        }


def _decisions(job, rows, decisions, chain):
    """Count a fresh mutation once. Group consecutive repair attempts with it."""
    for d in decisions:
        slot = d["slot"]
        last = slot
        while (
            last < len(rows)
            and rows[last]["operation"] == "repair"
            and rows[last]["parent"] == last
        ):
            last += 1
        attempt = rows[slot - 1]
        child = rows[last - 1]
        parent = rows[d["parent"] - 1]
        if child.get("edit", {}).get("anchor") != parent["slot"]:
            raise ValueError("Retry changed the anchor")
        evaluated = child["status"] == "evaluated"
        comparable = child["status"] in ("failed", "evaluated")
        any_changed = child.get("behavior") != parent.get("behavior") if comparable else None
        elite = population.archive(rows[:last], job.elite_size, rank_arrivals=job.rank_arrivals)
        yield {
            "job": job.key,
            "slot": slot,
            "anchor": d["parent"],
            "parent_policy": d["policy"],
            "phase": d["phase"],
            "eligible": d["eligible"],
            "votes": d["votes"],
            "flag": d["flagged"],
            "redirected": d["redirected"],
            "allowed": d["allowed"],
            "first_status": attempt["status"],
            "repairs": last - slot,
            "last_slot": last,
            "last_status": child["status"],
            "evaluated": evaluated,
            "behavior_changed": any_changed,
            "recovered": child.get("recovered"),
            "lost": child.get("lost"),
            "retained": last in elite,
            "in_lineage": last in chain,
            "selected": bool(chain and last == chain[-1]),
        }


def _pair(job, left, right, histories, data):
    keys = [f"{job.task}/{job.seed}/{m}" for m in (left, right)]
    a, b = (histories[k] for k in keys)
    first, reason, request, program = None, "identical", None, None
    for i, (l, r) in enumerate(zip(a, b, strict=True), start=1):
        different = l["request_sha256"] != r["request_sha256"]
        if different and request is None:
            request = i
        if l.get("policy") != r.get("policy") and program is None:
            program = i
        if first is not None:
            continue
        if different:
            first = i
            if (
                l.get("edit", {}).get("allowed") != r.get("edit", {}).get("allowed")
                and "edit" in l
                and "edit" in r
            ):
                reason = "permission"
            else:
                reason = "request"
        elif engine.decision(l) != engine.decision(r):
            first = i
            if "interrupted" in (l["status"], r["status"]):
                reason = "interruption"
            elif l.get("policy") == r.get("policy") and l.get("policy"):
                reason = "execution"
            else:
                reason = "reply"
    x, y = [data["test"][k] for k in keys]
    pairs = [
        (l["outcome"] == "success", r["outcome"] == "success")
        for l, r in zip(x["trials"], y["trials"], strict=True)
    ]
    return {
        "task": job.task,
        "repetition": job.repetition,
        "seed": job.seed,
        "left": left,
        "right": right,
        "first_difference": first,
        "reason": reason,
        "first_request_difference": request,
        "first_policy_difference": program,
        "same_selection": x["policy"] == y["policy"],
        "both_empty": x["policy"] is y["policy"] is None,
        "left_only": pairs.count((True, False)),
        "right_only": pairs.count((False, True)),
        "both": pairs.count((True, True)),
        "neither": pairs.count((False, False)),
        "test_delta_pp": 100 * (x["wins"] - y["wins"]) / len(pairs),
    }


def _opstats(items):
    counts = Counter(r["target"] or "none" for r in items)
    return {
        "evaluated": len(items),
        "targets": dict(counts),
        "ever_arrived": sum(r["arrivals"] > 0 for r in items),
        "earlier_veto": sum(r["earlier_veto"] for r in items),
        "eligible": sum(r["eligible"] for r in items),
        "flagged": sum(r["flag"] for r in items),
        "eligible_used": sum(r["eligible"] and r["times_used_as_parent"] > 0 for r in items),
        "eligible_last": sum(r["eligible"] and r["last"] for r in items),
        "flagged_used": sum(r["flag"] and r["times_used_as_parent"] > 0 for r in items),
    }


def _episode(file, task, seed, status, stage, counter):
    """Treat all absent records as assignments. Never infer a lift from a phase call."""
    counter["assigned"] += 1
    record = logs.read(file) if file.exists() else None
    if not record or record == LOST:
        if record == LOST:
            outcome = "interrupted"
        elif stage != "search":
            outcome = "empty"
        else:
            outcome = "unattempted"
        if status not in ("interrupted", "empty", "duplicate", "invalid"):
            raise ValueError(f"Missing episode {file}")
        counter[outcome] += 1
        return {"outcome": outcome, "steps": 0, "events": {}}
    ep = record["episode"]
    if ep["task"] != task or ep["seed"] != seed:
        raise ValueError("Wrong task or layout")
    n = len(ep["actions"])
    outcome = ep["outcome"]
    milestones = ep["milestones"]
    counter.update(recorded=1, actions=n, state_hashes=n + 1)
    counter[outcome] += 1
    counter["episode_s"] += ep["elapsed_s"]
    counter["policy_s"] += ep["policy_s"]
    rounded = record["capture"]["rounded_channels"]
    counter["rounded_resets"] += int(rounded > 0)
    counter["rounded_channels"] += rounded
    counter["censored"] += int(amendment.censored(ep))
    counter["runtime_faults"] += int(outcome in evaluation.ERRORS)
    counter["worker_exit"] += int(ep["error_type"] == "CandidateExited")
    counter.update(milestones.keys())
    if outcome in evaluation.ERRORS:
        counter["fault_" + (record["fault"].get("exception") or ep["error_type"] or outcome)] += 1
    return {
        "outcome": outcome,
        "steps": n,
        "events": milestones,
        "rounded": rounded,
        "error": ep["error_type"],
        "exception": record["fault"].get("exception"),
        "line": record["fault"].get("line"),
        "censored": amendment.censored(ep),
        "episode_s": ep["elapsed_s"],
        "policy_s": ep["policy_s"],
        "diagnosis": record.get("diagnosis", {}),
    }


def _trial(job, row, scene, ep, shape, counter):
    diag = ep.get("diagnosis", {})
    events = ep["events"]
    driver = diag.get("driver_steps", {})
    arrival = "place" in diag.get("reached", []) or "place" in diag.get("previous", {}).get(
        "reached", []
    )
    lift = MILESTONES[job.task][2] in events
    target = MILESTONES[job.task][4 if job.task == sim.PROCEDURAL else 3] in events
    start = diag.get("first")
    called = driver.get("place", 0) > 0
    if diag:
        counter["place_called"] += int(called)
        counter["arrival"] += int(arrival)
        counter["place_called_no_lift"] += int(called and not lift)
        counter["lifted_label_early"] += int(lift and start in ("perceive", "grasp"))
        counter["target_label_early"] += int(target and start in ("perceive", "grasp", "transport"))
        if ep["outcome"] != "success":
            counter[f"first_{start or 'uncertain'}"] += 1
            if ep["outcome"] not in evaluation.ERRORS:
                counter["unresolved_" + (start or "uncertain")] += 1
        if start == "place":
            counter["clearance_" + diag.get("clearance", {}).get("result", "unknown")] += 1
    return {
        "job": job.key,
        "slot": row["slot"],
        "status": row["status"],
        "scene": scene,
        "shape": shape,
        "outcome": ep["outcome"],
        "steps": ep["steps"],
        **{
            k: ep.get(k)
            for k in ("error", "exception", "line", "censored", "episode_s", "policy_s", "rounded")
        },
        "object": diag.get("object"),
        "first": start,
        "reason": diag.get("reason"),
        "called_place": called if diag else None,
        "arrival": arrival if diag else None,
        "stable": diag.get("stable"),
        "clearance": diag.get("clearance", {}).get("result"),
        "near": events.get(MILESTONES[job.task][0]),
        "grasp": events.get(MILESTONES[job.task][1]),
        "lift": events.get(MILESTONES[job.task][2]),
        "entry": events.get("entered"),
        "at_slot": events.get("at_slot"),
        "aligned": events.get("aligned"),
        "assembled": events.get("assembled"),
        "lost_assembly": events.get("lost_assembly"),
        "hanging": events.get("hanging"),
        "events": json.dumps(events, sort_keys=True),
    }


def _scenes(root, data, job, rows, counters, shapes, layouts, faults):
    for stage in workflow.STAGES:
        target = root / stage / job.key
        sub = counters[job.task][job.condition][stage]
        if stage == "search":
            for row in rows:
                for seed in job.scenes:
                    file = logs.folder(target, row["slot"]) / f"{seed}.json"
                    ep = _episode(file, job.task, seed, row["status"], stage, sub)
                    yield _trial(
                        job,
                        row,
                        seed,
                        ep,
                        shapes.get(seed) if job.task == sim.PROCEDURAL else None,
                        sub,
                    )
            continue
        result = data[stage][job.key]
        for panel in result["curve"] if stage == "validation" else [result]:
            path = target / str(panel["checkpoint"]) if stage == "validation" else target
            for t in panel["trials"]:
                seed = t["scene"]
                ep = _episode(path / f"{seed}.json", job.task, seed, t["outcome"], stage, sub)
                if any(ep[k] != t[k] for k in ("outcome", "steps", "events")):
                    raise ValueError("Panel disagrees with episode")
                if ep["outcome"] in (*evaluation.ERRORS, "interrupted", "empty"):
                    faults.append(
                        {
                            "job": job.key,
                            "stage": stage,
                            "checkpoint": panel["checkpoint"],
                            "scene": seed,
                            **{
                                k: ep.get(k)
                                for k in (
                                    "outcome",
                                    "steps",
                                    "error",
                                    "exception",
                                    "line",
                                    "censored",
                                    "policy_s",
                                )
                            },
                        }
                    )
                if stage == "test":
                    key = job.task, job.condition, seed
                    group = layouts[key]
                    group["assigned"] += 1
                    group["success"] += int(t["outcome"] == "success")
                    group["grasped"] += int(MILESTONES[job.task][1] in t["events"])
                    group["lifted"] += int(MILESTONES[job.task][2] in t["events"])
                    group["faults"] += int(t["outcome"] in evaluation.ERRORS)
                    group["stage"] += int(
                        {
                            "PegInsertionSide-v1": "entered",
                            "ProceduralKits-v1": "aligned",
                            "ToolHang": "assembled",
                        }[job.task]
                        in t["events"]
                    )


def _cost_check(data, counters):
    expected = analysis.costs(data)
    for stage in workflow.STAGES:
        count = Counter()
        for task in design.TASKS:
            for method in design.METHODS:
                count.update(counters[task][method][stage])
        reference = data["stages"][stage]["counts"]
        if (
            count["assigned"] != expected[stage]
            or count["recorded"] != reference.get("episodes", 0)
            or count["actions"] != reference.get("actions", 0)
            or count["state_hashes"] != reference.get("state_hashes", 0)
            or count["success"] != reference.get("native", 0)
            or count["interrupted"] != reference.get("lost_attempts", 0)
            or count["recorded"] + count["empty"] + count["unattempted"] + count["interrupted"]
            != count["assigned"]
        ):
            raise ValueError(f"Assignment coverage failed in {stage}")


def _recovery(root):
    """Do not credit concurrent work discarded after the first missing search scene."""
    result = []
    dispatch = root / "dispatch" / "search"
    for file in sorted(dispatch.rglob("intent.json")):
        if file.with_name("complete.json").exists():
            continue
        meta = logs.read(file)
        batch = meta["batch"]
        for i, scene in enumerate(batch["scenes"]):
            name = f"{scene}.json"
            target = root / "search" / batch["path"] / name
            side = file.with_name(name)
            item = logs.read(side)["record"] if side.exists() else None
            if target.is_file():
                label = "recorded" if item else "lost"
            else:
                label = "discarded" if item else "unreturned"
            result.append(
                {
                    "job": batch["key"],
                    "slot": int(Path(batch["path"]).name),
                    "position": i + 1,
                    "scene": scene,
                    "status": label,
                    "actions": len(item["episode"]["actions"]) if item else None,
                    "elapsed_s": item["episode"]["elapsed_s"] if item else None,
                    "ik_calls": item["cost"]["ik_calls"] if item else None,
                    "geometry_s": item["cost"]["geometry_s"] if item else None,
                }
            )
    return result


def _mutation_counts(items):
    return {
        "n": len(items),
        "unique_parents": len({d["parent_policy"] for d in items}),
        "immediately_evaluated": sum(d["first_status"] == "evaluated" for d in items),
        "retries": sum(d["repairs"] for d in items),
        "eventually_evaluated": sum(d["evaluated"] for d in items),
        "behavior_unchanged": sum(d["behavior_changed"] is False for d in items),
        "with_native_recovery": sum(bool(d["recovered"]) for d in items),
        "recovered": sum(d["recovered"] or 0 for d in items),
        "lost": sum(d["lost"] or 0 for d in items),
        "retained": sum(d["retained"] for d in items),
        "in_lineage": sum(d["in_lineage"] for d in items),
        "selected": sum(d["selected"] for d in items),
    }


def _method_stats(select, decisions, opportunities, layouts, plan, task):
    modes = Counter(r["origin"] for r in select)
    contrib = Counter()
    for r in select:
        contrib[r["origin"]] += r["test_wins"]
    n = len(select)
    total = sum(contrib.values())
    x = [r["test_wins"] for r in select]
    y = [r["success"] for r in layouts]
    if total != sum(y):
        raise ValueError("Layout and repetition tallies disagree")
    return {
        "n": n,
        "selected_origins": dict(modes),
        "wins_by_origin": dict(contrib),
        "has_mutation": sum(r["has_mutation"] for r in select),
        "wins_with_mutation": sum(r["test_wins"] for r in select if r["has_mutation"]),
        "has_repair": sum(r["has_repair"] for r in select),
        "winner_comparisons": dict(Counter(r["comparison"] for r in select)),
        "changed_zero_tie_test_wins": sum(
            r["test_wins"] for r in select if r["comparison"] == "zero_tie"
        ),
        "founder_wins": sum(r["founder_wins"] for r in select),
        "final_search_wins": sum(r["final_search_wins"] for r in select),
        "search_improved": sum(r["final_search_wins"] > r["founder_wins"] for r in select),
        "test_wins": total,
        "test_attempt_budget": n * len(plan["panels"][task]["test"]),
        "positive_searches": sum(value > 0 for value in x),
        "positive_layouts": sum(value > 0 for value in y),
        "largest_lineage_share": max(x) / total if total else None,
        "largest_layout_share": max(y) / total if total else None,
        "opportunities": _opstats(opportunities),
        "mutation_counts": {
            k: _mutation_counts(sub)
            for k, sub in (
                ("all", decisions),
                ("eligible", [d for d in decisions if d["eligible"]]),
                ("flagged", [d for d in decisions if d["flag"]]),
                ("redirected", [d for d in decisions if d["redirected"]]),
            )
        },
    }


def _pairs(items):
    return {
        "n": len(items),
        "first_difference": dict(Counter(r["reason"] for r in items)),
        "same_selection": sum(r["same_selection"] for r in items),
        "both_empty": sum(r["both_empty"] for r in items),
        "test_layouts_switching": sum(r["left_only"] + r["right_only"] for r in items),
        "test_left_only": sum(r["left_only"] for r in items),
        "test_right_only": sum(r["right_only"] for r in items),
        "test_both": sum(r["both"] for r in items),
        "test_neither": sum(r["neither"] for r in items),
        "contribution_by_first_difference_pp": {
            k: sum(r["test_delta_pp"] for r in items if r["reason"] == k) / len(items)
            for k in sorted({r["reason"] for r in items})
        },
        "test_delta_pp": mean(r["test_delta_pp"] for r in items),
    }


def export(root, data, events, destination):
    plan = data["manifest"]["identity"]["plan"]
    joblist = list(design.jobs(plan))
    shapes = {}
    for scenes in plan["panels"][sim.PROCEDURAL].values():
        shapes.update(zip(scenes, analysis._strata(sim.PROCEDURAL, scenes), strict=True))
    counts = {
        t: {m: {s: Counter() for s in workflow.STAGES} for m in design.METHODS}
        for t in design.TASKS
    }
    layouts = defaultdict(Counter)
    pairs, decisions, select, opportunities, search, failed, errors = [], [], [], [], [], [], []
    histories = {}
    for j, job in enumerate(joblist):
        path = root / "search" / job.key
        run = data["search"][job.key]
        rows = [logs.read(logs.folder(path, i) / "decision.json") for i in range(1, job.slots + 1)]
        for row in rows:
            if row["status"] in ("invalid", "duplicate", "failed", "interrupted"):
                failed.append(
                    {
                        "job": job.key,
                        "slot": row["slot"],
                        "operation": row["operation"],
                        "status": row["status"],
                        "message": row.get("diagnostic", ""),
                    }
                )
        histories[job.key] = rows
        item, chain = _pick(rows, job, data["validation"][job.key], data["test"][job.key])
        select.append(item)
        decisions.extend(_decisions(job, rows, run["decisions"], chain))
        opportunities.extend(_opportunities(job, rows, chain))
        search.extend(_scenes(root, data, job, rows, counts, shapes, layouts, errors))
        if (j + 1) % len(design.METHODS) == 0:
            pairs.extend(_pair(job, a, b, histories, data) for a, b in analysis.CONTRASTS)
            histories.clear()
    _cost_check(data, counts)
    by_scene = [
        {
            "task": t,
            "method": m,
            "scene": s,
            "shape": shapes.get(s) if t == sim.PROCEDURAL else None,
            **dict(row),
        }
        for (t, m, s), row in layouts.items()
    ]
    if len(search) != plan["budget"]["search"] or len(select) != plan["budget"]["searches"]:
        raise ValueError("Incomplete diagnostic ledger")
    result = {
        "study": plan["id"],
        "usage_by_stage": counts,
        "runtime_differences": events,
        "incomplete_batches": _recovery(root),
        "methods": {},
        "pairs": {},
        "rejections": dict(Counter(r["status"] for r in failed)),
    }
    for task in design.TASKS:
        result["methods"][task] = {}
        for method in design.METHODS:

            def subset(items, t=task, m=method):
                return [r for r in items if r["job"].split("/")[::2] == [t, m]]

            scenes = [r for r in by_scene if r["task"] == task and r["method"] == method]
            result["methods"][task][method] = _method_stats(
                subset(select), subset(decisions), subset(opportunities), scenes, plan, task
            )
        result["pairs"][task] = {
            f"{a}_minus_{b}": _pairs(
                [r for r in pairs if (r["task"], r["left"], r["right"]) == (task, a, b)]
            )
            for a, b in analysis.CONTRASTS
        }
    destination.mkdir(parents=True)
    for name, items in (
        ("lineages", select),
        ("decisions", decisions),
        ("opportunities", opportunities),
        ("search_trials", search),
        ("test_layouts", by_scene),
        ("pairs", pairs),
        ("panel_faults", errors),
        ("rejections", failed),
    ):
        if items:
            _csv(destination / f"{name}.csv", items)
    _json(destination / "diagnostics.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument(
        "--registered", type=Path, help="Also emit all frozen study tables and plots"
    )
    parser.add_argument(
        "--videos", type=Path, help="Also render and verify the prescribed cases on the GPU"
    )
    args = parser.parse_args()
    with amendment.applied() as events:
        data = workflow.run("test", rehearsal_root=args.rehearsal, audit=True)
    if args.registered:
        tables.export(data, args.registered)
    summary = export(args.rehearsal or register.ROOT, data, events, args.directory)
    print(summary["study"], "diagnostic tables exported after verifying all stages")
    print("Shared timing differences", len(events), flush=True)
    if args.videos:
        from . import main_videos

        main_videos.render(args.rehearsal or register.ROOT, data, args.videos)


if __name__ == "__main__":
    main()
