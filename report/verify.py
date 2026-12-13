"""Recompute the published numerical comparisons from their CSVs, without a GPU or API."""

import csv
import json
from collections import defaultdict
from functools import cache
from statistics import mean

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import analysis, config, paired
from search import numeric, program
from search.repair import rules

from .build import DATA, STARTS

CONFIGS = DATA.parent / "configs"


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


def _proposals(cfg, lineage, decisions):
    """Regenerate every numeric proposal from the allowed edit and seeded menu."""
    rows = {int(r["slot"]): r for r in lineage}
    changes = {int(d["slot"]): d for d in decisions}
    check(len(rows) == len(lineage) == cfg.slots, "proposal count")
    check(set(rows) == set(range(1, cfg.slots + 1)), "slot sequence")
    check(len(changes) == len(decisions) and set(changes) == set(rows) - {1}, "edits")
    history = []
    best = 0
    for slot in sorted(rows):
        row = rows[slot]
        edit = None
        check(row["status"] == "evaluated", "proposal status")
        successes = int(row["successes"])
        check(row["start"] == cfg.peg_start and 0 <= successes <= len(cfg.scenes), "search counts")
        best = max(best, successes / len(cfg.scenes))
        check(
            float(row["best"]) == best and int(row["charged"]) == slot * len(cfg.scenes), "budget"
        )
        if slot > 1:
            decision = changes[slot]
            anchor = int(decision["parent"])
            check(1 <= anchor < slot and row["parent"] == str(anchor), "parent slot")
            parent = rows[anchor]
            check(decision["policy"] == parent["policy"], "parent source")
            counts = {p: int(decision[p + "_failures"]) for p in numeric.VALUES}
            successes = int(parent["successes"])
            check(
                sum(counts.values()) + int(decision["uncertain"]) + successes == len(cfg.scenes),
                "parent counts",
            )
            phase = next((p for p, count in counts.items() if count >= 2), None)
            votes = int(decision["votes"])
            check(0 <= votes <= counts["place"], "placement vote denominator")
            flag = phase == "place" and votes >= 2 and 2 * votes > counts["place"]
            review = {"phase": phase, "redirect": flag}
            allowed = rules.allowed(cfg, review, slot, parent_successes=successes)
            coin = phase == "place" and rules.uses_coin(cfg.condition, successes)
            check(decision["phase"] == (phase or "") and decision["flagged"] == str(flag), "votes")
            check(decision["eligible"] == str(phase == "place"), "eligibility")
            check(
                decision["redirected"] == str(phase == "place" and allowed == "grasp"),
                "redirection",
            )
            check(decision["draw"] == (str(rules.random_draw(cfg, slot)) if coin else ""), "draw")
            check(row["allowed"] == decision["allowed"] == (allowed or ""), "permission")
            edit = {"allowed": allowed, "anchor": anchor}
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
        history.append({"parameters": expected})
    return rows


def _panel(job, rows, split, checkpoint, leader, resets, seen):
    group = [r for r in rows if r["panel"] == split and int(r["checkpoint"]) == checkpoint]
    scenes = getattr(job, split)
    check(sorted(int(r["scene"]) for r in group) == sorted(scenes), "panel scenes")
    for row in group:
        check(
            row["program"] == leader["slot"] and row["policy"] == leader["policy"], "panel source"
        )
        check(
            row["panel_status"] == "evaluated" and row["outcome"] in ("success", "truncated"),
            "outcome",
        )
        check(int(row["score"]) == int(row["outcome"] == "success"), "native success")
        scene = int(row["scene"])
        check(resets.setdefault(scene, row["reset_hash"]) == row["reset_hash"], "reset")
        key = (split, row["policy"], scene)
        observed = row["outcome"], int(row["steps"]), row["actions_hash"]
        check(seen.setdefault(key, observed) == observed, "repeated actions or outcome")
    return sum(int(r["score"]) for r in group)


def _scores(job, slots, tables, resets, seen):
    cfg = job.config
    search = _proposals(cfg, tables["lineage"], tables["decisions"])
    points, panels = tables["checkpoints"], tables["panels"]
    check(len(tables["runs"]) == 1, "summary row")
    summary = tables["runs"][0]
    check(sorted(int(p["checkpoint"]) for p in points) == slots, "checkpoint slots")
    check(len(panels) == len(points) * len(job.validation) + len(job.research), "panel length")
    area = best = last = 0
    ranking = []
    for p in sorted(points, key=lambda x: int(x["checkpoint"])):
        step, leader = int(p["checkpoint"]), search[int(p["slot"])]
        check(int(p["slot"]) <= step, "future checkpoint leader")
        check(
            float(p["search_rate"]) == float(search[step]["best"])
            and float(p["search_rate"]) == int(leader["successes"]) / len(cfg.scenes),
            "checkpoint search leader",
        )
        n = _panel(job, panels, "validation", step, leader, resets, seen)
        rate = n / len(job.validation)
        charged = step * len(cfg.scenes)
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


def verify(prefix="peg", focal="clearance", data=DATA):
    """Independently recover the per-seed scores, then repeat the declared bootstrap."""
    published = json.loads((data / f"{prefix}-paired.json").read_text())
    seen, resets, designs = {}, {}, {}
    total = proposals = assignments = 0
    for start in STARTS:
        name = f"{prefix}-{start}"
        spec = json.loads((CONFIGS / f"{name}.json").read_text())
        plan = config.build(spec)
        keys = {j.key for j in plan.jobs}
        tables = {
            t: _group(data / f"{name}-{t}.csv", keys)
            for t in ("runs", "lineage", "checkpoints", "decisions", "panels")
        }
        scores = {}
        for job in plan.jobs:
            group = {k: v[job.key] for k, v in tables.items()}
            scores[job.config.seed, job.method] = _scores(
                job, spec["checkpoints"], group, resets, seen
            )
            total += 1
            proposals += len(group["lineage"])
            assignments += len(group["panels"])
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
    return {
        "searches": total,
        "proposals": proposals,
        "panel_assignments": assignments,
        "program_scene_pairs": len(seen),
        "repeat_assignments": assignments - len(seen),
        "selected_programs": len({p for split, p, _ in seen if split == "research"}),
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
