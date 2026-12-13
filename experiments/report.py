"""Rebuild human-readable reports, vector plots and tidy tables from sealed results."""

import csv
import json
from collections import Counter
from html import escape

from search import logs, variation
from search._check import PHASES

from . import records


def _text(string):
    # Keep user notes as text in Markdown, including when a report is shared.
    return escape(" ".join(string.splitlines())).replace("|", "&#124;")


def _write(path, content):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    tmp.replace(path)


def _csv(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def _search_trials(root, jobs, tasks):
    """Include every charged scene, including failed attempts and unused allocations."""
    for job in jobs:
        history = logs.read(root / "searches" / job["key"] / "checkpoint.json")["history"]
        common = {k: job[k] for k in ("task", "method", "seed")}
        for row in history:
            trials = {t["seed"]: t for t in row["trials"]}
            for index, scene in enumerate(tasks[job["task"]]["search"]):
                trial = trials.get(scene, {})
                feedback = trial.get("feedback", {})
                diagnosis = feedback.get("diagnosis", {})
                yield {
                    **common,
                    "slot": row["slot"],
                    "scene": scene,
                    "policy": row.get("policy"),
                    "status": row["status"],
                    "attempted": int(index < row["simulator_calls"]),
                    "outcome": feedback.get("outcome"),
                    "steps": feedback.get("steps"),
                    "progress": trial.get("progress"),
                    "first_failure": diagnosis.get("first"),
                    "stable": int(bool(diagnosis.get("stable"))) if diagnosis else None,
                    "clearance": diagnosis.get("clearance", {}).get("result"),
                    "ik_calls": trial.get("ik_calls"),
                    "actions_hash": trial.get("actions"),
                    "reset_hash": trial.get("reset"),
                }


def _panels(jobs, tasks):
    """Keep one row per charged scene. An interrupted panel scores zero throughout."""
    for job in jobs:
        layout = tasks[job["task"]]
        panels = [("validation", p["checkpoint"], p["validation"]) for p in job["curve"]]
        panels.append(("research", job["selected_at"], job["research"]))
        for split, checkpoint, result in panels:
            trials = {t["seed"]: t for t in result["trials"]}
            for scene in layout[split]:
                trial = trials.get(scene, {})
                feedback = trial.get("feedback", {})
                yield {
                    "task": job["task"],
                    "method": job["method"],
                    "seed": job["seed"],
                    "panel": split,
                    "checkpoint": checkpoint,
                    "program": result["slot"],
                    "policy": result["policy"],
                    "scene": scene,
                    "panel_status": result["status"],
                    "outcome": feedback.get("outcome"),
                    "score": int(
                        result["status"] != "interrupted" and feedback.get("outcome") == "success"
                    ),
                    "steps": feedback.get("steps"),
                    "actions_hash": trial.get("actions"),
                    "reset_hash": trial.get("reset"),
                }


def _tables(root, jobs, tasks):
    runs, checkpoints, decisions = [], [], []
    for job in jobs:
        common = {k: job[k] for k in ("task", "method", "seed")}
        runs.append(
            {
                **common,
                "checkpoint": job["selected_at"],
                "program": job["research"]["slot"],
                "policy": job["research"]["policy"],
                "research_successes": job["research"]["successes"],
                "research_episodes": job["research"]["episodes"],
                "validation_rate": job["validation_rate"],
                "research_rate": job["research_rate"],
                "auc": job["auc"],
                **job["usage"],
            }
        )
        for point in job["curve"]:
            validation = point["validation"]
            checkpoints.append(
                {
                    **common,
                    **{k: v for k, v in point.items() if k != "validation"},
                    "slot": validation["slot"],
                    "successes": validation["successes"],
                    "episodes": validation["episodes"],
                    "validation_rate": validation["rate"],
                }
            )
        for edit in job["decisions"]:
            decisions.append(
                {
                    **common,
                    **{k: v for k, v in edit.items() if not isinstance(v, dict)},
                    **{f"{p}_failures": edit["failures"][p] for p in PHASES},
                    **{f"{p}_steps": edit["driver_steps"].get(p, 0) for p in PHASES},
                    "clearance_checks": json.dumps(edit["checks"], sort_keys=True),
                    "objects": json.dumps(edit["objects"], sort_keys=True),
                }
            )
    _csv(root / "runs.csv", runs)
    _csv(root / "search.csv", list(_search_trials(root, jobs, tasks)))
    _csv(root / "panels.csv", list(_panels(jobs, tasks)))
    _csv(root / "checkpoints.csv", checkpoints)
    if decisions:
        _csv(root / "decisions.csv", decisions)
    if "lineage" in jobs[0]:
        _csv(root / "lineage.csv", [row for job in jobs for row in job["lineage"]])
    if "variants" in jobs[0]:
        _csv(
            root / "variants.csv",
            [{**v, "solved": json.dumps(v["solved"])} for job in jobs for v in job["variants"]],
        )


def interval(stat, *, delta=False):
    """Format fractions as percentages or percentage-point differences."""
    value = 100 * stat["mean"]
    label = f"{value:+.1f} pp" if delta else f"{value:.1f}%"
    if stat["ci95"]:
        a, b = stat["ci95"]
        label += f" [{100 * a:.1f}, {100 * b:.1f}]"
    return label


def _opportunities(stats, probability):
    lines = [
        "### Edit opportunities",
        "",
        "| Method | New mutations | Eligible | Flagged | Redirected | Flag rate | Redirection rate |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    costs = [
        "| Method | Searches with eligible parents | Searches with flags | Distinct eligible parents | Flagged / unflagged parents | Proposals per parent | Search episode slots per parent |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for method, row in stats.items():
        o = row["opportunities"]
        n = row["research_rate"]["n"]
        rates = [
            f"{o[k] / o['eligible']:.1%}" if o["eligible"] else "undefined"
            for k in ("flagged", "redirected")
        ]
        lines.append(
            f"| {method} | {o['mutations']} | {o['eligible']} | {o['flagged']} | "
            f"{o['redirected']} | {rates[0]} | {rates[1]} |"
        )
        cost = [
            f"{o[k]:.1f}" if o.get(k) is not None else "—"
            for k in ("proposals_per_eligible_parent", "search_slots_per_eligible_parent")
        ]
        costs.append(
            f"| {method} | {o['eligible_searches']}/{n} | {o['flagged_searches']}/{n} | "
            f"{o['unique_eligible']} | {o['unique_flagged']} / {o['unique_unflagged']} | "
            f"{cost[0]} | {cost[1]} |"
        )
    lines += [
        "",
        (
            "Eligible means the phase rule chose placement. Flagged means geometry recommended "
            "a grasp edit. Redirected counts actual permissions. Both rates use eligible decisions "
            "as the denominator. Retries are excluded."
        ),
    ]
    if "random" in stats and probability is not None:
        lines += ["", f"The random method used a planned probability of {probability:.1%}."]
    if "adaptive" in stats:
        lines += [
            "",
            (
                "On eligible placement decisions, adaptive uses clearance when the selected parent "
                "has zero native successes. Otherwise it redirects randomly with probability "
                f"{probability:.1%}. The draw column in decisions.csv records each coin flip."
            ),
        ]
    lines += [
        "",
        *costs,
        "",
        (
            "Costs divide the full search budget by the number of distinct eligible parent programs "
            "within each method, including the cost of searches with no eligible parents. "
            "A dash indicates no eligible parent."
        ),
    ]
    if not any(row["opportunities"]["flagged"] for row in stats.values()):
        lines += [
            "",
            (
                "**No geometry flag occurred in this sample.** These searches provide no "
                "examples of the proposed redirection."
            ),
        ]
    return lines


def _sweep(jobs, sweep):
    series = {j["method"]: j["variants"] for j in jobs}
    old, new = variation.pair(series)
    a, b = series[old], series[new]
    fields = [k for k in a[0] if k not in ("parent", "measurement", "approach", "grip_rule")]
    fields = fields[: fields.index("slot")]
    headers = " | ".join(k.replace("_", " ").capitalize() for k in fields)
    n = sweep["pairs"]
    lines = [
        "### Paired search outcomes",
        "",
        (
            f"On {n} variant–scene pairs, {old} solved {sweep[old]}/{n} "
            f"and {new} solved {sweep[new]}/{n} "
            f"({100 * sweep['difference']:+.1f} percentage points). {new.capitalize()} alone solved "
            f"{sweep['wins']}, {old} alone solved {sweep['losses']}, both solved {sweep['both']} "
            f"and neither solved {sweep['neither']}."
        ),
        "",
        f"The table gives {old} / {new} counts. [Download the per-variant results](variants.csv).",
        "",
        f"| Slot | {headers} | Carried | Reached placement | Stable failed holds | Insertions |",
        "|---:|" + "---|" * len(fields) + "---:|---:|---:|---:|",
    ]
    for left, right in zip(a, b, strict=True):
        counts = " | ".join(
            f"{left[k]} / {right[k]}"
            for k in ("carried", "reached", "stable_failures", "successes")
        )
        values = " | ".join(str(left[k]) for k in fields)
        lines.append(f"| {left['slot']} | {values} | {counts} |")
    lines += [
        "",
        (
            "The variants reuse one recorded controller and the same scene panel. They do not "
            "provide independent search repetitions. Stable holds count failed placement attempts "
            "with sufficient sensor evidence. Only native insertions count as successes."
        ),
    ]
    return lines


def _task(task, jobs, stats, baseline, probability, sweep):
    lines = [
        f"## {task}",
        "",
        f"![Development curves and research scores]({task}.svg)",
        "",
        f"Baseline is **{baseline}**. Differences are in percentage points.",
        "",
        "| Method | Searches | Research success | Paired difference | Best validation | Normalized area |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method, row in stats.items():
        score = row["research_rate"]
        delta = (
            interval(row["paired"]["research_rate"], delta=True) if "paired" in row else "reference"
        )
        lines.append(
            f"| {method} | {score['n']} | {interval(score)} | {delta} | "
            f"{interval(row['validation_rate'])} | {interval(row['auc'])} |"
        )
    for other, paired in stats.get("clearance", {}).get("controls", {}).items():
        lines += [
            "",
            (
                f"Clearance minus {other} on the research panel was "
                f"{interval(paired['research_rate'], delta=True)} across paired searches."
            ),
        ]
    lines += [
        "",
        "### Individual searches",
        "",
        "| Method | Seed | Chosen checkpoint | Program slot | Validation | Research | Episodes run / charged | Tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for job in jobs:
        c = job["usage"]
        slot = job["research"]["slot"]
        program = (
            f"[{slot}](searches/{job['key']}/slots/{slot:04d}/program.py)" if slot else "empty"
        )
        used = c["search_calls"] + c["validation_calls"] + c["research_calls"]
        charged = c["charged_search"] + c["charged_validation"] + c["charged_research"]
        final = job["research"]
        lines.append(
            f"| {job['method']} | {job['seed']} | {job['selected_at'] or '—'} | {program} | "
            f"{job['validation_rate']:.1%} | {final['successes']}/{final['episodes']} | "
            f"{used}/{charged} | {c['input_tokens'] + c['output_tokens']:,} |"
        )
    if sweep:
        lines += ["", *_sweep(jobs, sweep)]
    elif "legacy" not in stats:
        lines += ["", *_opportunities(stats, probability)]
    lines += ["", "### Search failures", ""]
    for method in stats:
        failures = Counter()
        for job in jobs:
            if job["method"] == method:
                failures.update(job["reasons"])
        detail = ", ".join(f"`{k}` {v}" for k, v in failures.most_common())
        lines.append(
            f"- **{method}** recorded {sum(failures.values())} unsuccessful episodes"
            + (f" ({detail})." if detail else ".")
        )
    return lines


def render(root):
    from . import charts

    with logs.locked(root):
        manifest, result = records.results(root)
        note = records.conclusion(root, result)
        spec, usage = manifest["spec"], result["usage"]
        _tables(root, result["jobs"], spec["tasks"])
        attempted = sum(usage[k + "_calls"] for k in ("search", "validation", "research"))
        lines = [
            f"# {spec['id']}",
            "",
            f"Development experiment · {spec['mode']} · {manifest['created']} · "
            f"`{manifest['git']['commit'] or 'unknown revision'}`"
            + (" (modified checkout)" if manifest["git"]["dirty"] else ""),
            "",
            f"**Hypothesis.** {_text(spec['hypothesis'])}",
            "",
            f"**Motivation.** {_text(spec['motivation'])}",
            "",
            (
                "All scenes belong to development. Only search scenes affect proposals. Validation selects "
                "one program per search and the separate research panel scores that selection."
            ),
            "",
            "## Cost and reproducibility",
            "",
            (
                f"- {usage['proposals']:,} proposal slots including {usage['invalid']} invalid and "
                f"{usage['duplicates']} duplicate proposals. {attempted:,} simulator calls out of "
                f"{manifest['plan']['budget']['episodes']:,} charged slots, {usage['steps']:,} recorded actions."
            ),
            (
                f"- {usage['input_tokens']:,} input and {usage['output_tokens']:,} output tokens attributed to methods. "
                f"Live requests totalled {usage['live_calls']:,} with "
                f"{usage['live_input_tokens'] + usage['live_output_tokens']:,} known tokens. "
                f"Unknown usage affected {usage['unknown_usage']} slots."
            ),
            (
                f"- {usage['search_s']:.2f} s in search and {usage['scoring_episode_s']:.2f} s in scoring episodes. "
                f"Search includes {usage['geometry_s']:.2f} s in diagnostics and {usage['ik_calls']:,} alternative IK calls."
            ),
            "- [Frozen design](manifest.json) · [Results](results.json) · [Searches](runs.csv) · "
            "[Search scenes](search.csv) · [Checkpoints](checkpoints.csv) · [Panel outcomes](panels.csv)"
            + (
                " · [Decisions](decisions.csv)"
                if any(j["decisions"] for j in result["jobs"])
                else ""
            )
            + (" · [Offline replay plan](replay.json)" if result["replayable"] else ""),
        ]
        if "active_s" in result:
            if result.get("partial_time"):
                lines.append(
                    f"- Recorded at least {result['active_s']:.2f} s of active wall time. "
                    "A session ended without a final timing checkpoint."
                )
            else:
                lines.append(f"- Active wall time was {result['active_s']:.2f} s across sessions.")
        if "peg_start" in spec:
            lines += [
                "",
                (
                    f"**Numerical search from the {spec['peg_start']} start.** "
                    "All runs share one modified controller. The search seeds vary local edits and "
                    "parent selection. Intervals describe only that variation, with the controller "
                    "and layouts fixed. [Inspect every edit and its parent](lineage.csv)."
                ),
            ]
        if usage["interrupted"]:
            lines += [
                "",
                (
                    f"**Incomplete evidence.** {usage['interrupted']} interrupted slots or panels consumed budget. "
                    "Treat the affected comparisons as incomplete."
                ),
            ]
        if note:
            lines += [
                "",
                "## Interpretation",
                "",
                f"**Failure analysis.** {_text(note['analysis'])}",
                "",
                f"**Conclusion.** {_text(note['finding'])}",
                "",
                f"**Next hypothesis.** {_text(note['next_hypothesis'])}",
            ]
        if result["maniskill_paired"]:
            lines += ["", "## Mean paired difference across the ManiSkill tasks", ""]
            for method, row in result["maniskill_paired"].items():
                lines.append(
                    f"- {method} minus {spec['baseline']} in research success was "
                    f"{interval(row['research_rate'], delta=True)}."
                )
        for task, stats in result["statistics"].items():
            jobs = [j for j in result["jobs"] if j["task"] == task]
            tmp = root / f"{task}.svg.tmp"
            charts.draw(tmp, task, jobs, stats)
            tmp.replace(root / f"{task}.svg")
            probability = spec["tasks"][task].get("redirect_probability")
            lines += [
                "",
                *_task(task, jobs, stats, spec["baseline"], probability, result.get("sweep")),
            ]
        lines += [
            "",
            "## Reading these results",
            "",
            (
                "A search is the unit of replication. Brackets give descriptive 95% bootstrap intervals across "
                "search seeds with the scene panels fixed. Paired differences resample the same seeds together. "
                "One repetition gives no interval. Few repetitions or constant scores can give misleadingly narrow intervals."
            ),
            "",
            (
                "Validation curves show the best score by each checkpoint. Where shown, the token axis uses mean attributed "
                "tokens at each checkpoint. Normalized area uses trapezoids over charged search episodes starting from zero. "
                "Empty archives receive zero. Replaying a transcript repeats the original proposals and cannot add an independent seed."
            ),
        ]
        _write(root / "report.md", "\n".join(lines) + "\n")
    return root / "report.md"
