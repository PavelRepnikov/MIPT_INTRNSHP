"""Audit the coverage and effect of placement measurements over all evaluated peg proposals."""

import argparse
import json
from collections import Counter, defaultdict
from contextlib import closing, nullcontext
from pathlib import Path

from collection import pool
from experiments import records
from search import evaluation, logs
from study import design, register
from study.ledger import Journal
from study.rollouts import LOST, Trials

from . import diagnostics, race_eval, race_plan, rank_eval, refit_eval, uptake_plan
from .check_main import require, rows
from .uptake_plan import PLAN, ROOT, TASK

METHODS = ("phase", "fresh")
CONDITIONS = ("full", "masked")
METRICS = ("native", "fault", "lift", "entry", "lost")
COVERAGE = ("direct", "motion", "positive", "four")


def match_resets(source, journal, scenes):
    """Use the exact original public resets. MatchedStarts rechecks physical state and capture."""
    origin = source / TASK / "starts"
    target = journal.path / TASK / "starts"
    if not journal.readonly:
        target.mkdir(parents=True, exist_ok=True)
    for seed in scenes:
        file = target / f"{seed}.bin"
        data = (origin / file.name).read_bytes()
        if not file.exists() and not journal.readonly:
            require(
                journal.saved["count"] == 0 and not journal.saved["pending"],
                "missing matched reset",
            )
            temp = file.with_suffix(".tmp")
            temp.write_bytes(data)
            temp.rename(file)
        require(file.read_bytes() == data, "same public reset as the validation experiment")


def run(plan, *, audit):
    lock = register.verify(history=True, runtime=not audit)
    commit = register.publication(PLAN)
    # Validate the sealed full executions before reading a single outcome for this comparison.
    _, base, costs = race_eval.run(audit=True)
    register.git("merge-base", "--is-ancestor", commit, costs["code_revision"])
    reference = [t for t in base if t["task"] == TASK]
    require(len(reference) == 17080, "validation peg assignments")
    identity = {
        "id": uptake_plan.ID,
        "plan": plan,
        "plan_commit": commit,
        "full_seal": costs["seal"],
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "transform": records.file_hash(Path(refit_eval.__file__)),
    }
    jobs = {j.key: j for j in design.jobs(lock["plan"]) if j.task == TASK}
    if not ROOT.exists():
        if audit:
            raise FileNotFoundError(ROOT)
        ROOT.mkdir(parents=True)
        logs.write(
            ROOT / "manifest.json",
            {
                "identity": identity,
                "created": records.now(),
                "revision": register.git("rev-parse", "HEAD").decode().strip(),
            },
        )
    stage = ROOT / "development"
    scenes = plan["panels"][TASK]
    with logs.locked(ROOT):
        manifest = logs.read(ROOT / "manifest.json")
        require(manifest["identity"] == identity, "frozen masks and validation seal")
        journal = Journal(stage, logs.digest(manifest), readonly=audit)
        match_resets(race_plan.ROOT / "development", journal, scenes)
        timer = nullcontext() if journal.readonly else records.ActiveTimer(stage)
        executor = Trials if journal.readonly else pool.SceneTrials
        cases = []
        with (
            timer as clock,
            closing(
                executor(journal, lock["simulators"], clock.checkpoint if clock else None)
            ) as trials,
        ):
            for i, item in enumerate(plan["schedule"], 1):
                key = item["job"]
                src = refit_eval.intervention(register.ROOT, item)
                path = stage / key / str(item["slot"])
                group = trials.score(path, jobs[key], scenes, src)
                rank_eval._validate_dispatch(ROOT, item, scenes)
                cases.extend({**item, **v} for v in group)
                if not journal.readonly:
                    print(
                        f"Development {i}/{len(plan['schedule'])} {key} {item['slot']}", flush=True
                    )
        timing = logs.read(stage / "timing.json")
        require(
            not timing["running"]
            and len(cases) == plan["episodes"]
            and trials.counts["episodes"] + trials.counts["lost_attempts"] == plan["episodes"],
            "masked assignment count",
        )
        evidence = {"cases": cases, "counts": dict(trials.counts), "timing": timing}
        seal = journal.finish(evidence)
    return (
        reference,
        cases,
        {
            "seal": seal,
            "full_seal": costs["seal"],
            "counts": dict(trials.counts),
            "timing": timing,
            "policies": len(plan["schedule"]),
            "episodes": len(cases),
            "reused": len(reference),
            "requests": 0,
            "code_revision": manifest["revision"],
        },
    )


def paired(full, masked):
    """Measure changes only on complete pairs, checking every common state hash."""
    if full == LOST or masked == LOST:
        return None, None
    a, b = full["episode"], masked["episode"]
    require(
        all(a[k] == b[k] for k in ("seed", "task", "reset_sensor_hash", "layout_hash"))
        and a["reset_sensor_hash"] is not None,
        "paired input",
    )
    common = 0
    for x, y in zip(a["actions"], b["actions"], strict=False):
        if logs.digest(x) != logs.digest(y):
            break
        common += 1
    require(
        len(a["state_hashes"]) == len(a["actions"]) + 1
        and len(b["state_hashes"]) == len(b["actions"]) + 1
        and a["state_hashes"][: common + 1] == b["state_hashes"][: common + 1],
        "common action prefix",
    )
    if common == len(a["actions"]) == len(b["actions"]):
        require(
            full["success"] == masked["success"] and a["milestones"] == b["milestones"],
            "identical trajectory",
        )
    return common, common != len(a["actions"]) or common != len(b["actions"])


def read_trial(root, case):
    path = root / "development" / case["job"] / str(case["slot"]) / f"{case['scene']}.json"
    record = logs.read(path)
    require((record == LOST) == (case["outcome"] == "interrupted"), "lost assignment")
    if record != LOST:
        ep = record["episode"]
        require(
            record["policy"] == case["policy"]
            and ep["task"] == TASK
            and ep["seed"] == case["scene"]
            and ep["outcome"] == case["outcome"]
            and ep["milestones"] == case["events"]
            and len(ep["actions"]) == case["steps"],
            "paired execution",
        )
    return record


def measurements(plan, full, masked):
    reference = {(x["policy"], x["scene"]): x for x in full}
    changes = {(x["original"], x["scene"]): x for x in masked}
    require(len(reference) == len(full) and len(changes) == len(masked), "unique paired trials")
    masks = {r["policy"]: r["mask"] for r in plan["proposals"]}
    require(
        set(reference) == {(k, s) for k in masks for s in plan["panels"][TASK]}
        and set(changes) == {(k, s) for k, s in reference if masks[k] != k},
        "all full and hidden trajectories",
    )
    result = []
    for key, base in reference.items():
        policy, seed = key
        altered = changes.get(key)
        a = read_trial(race_plan.ROOT, base)
        b = a if altered is None else read_trial(ROOT, altered)
        common, changed = paired(a, b)
        hidden = altered or base
        require(hidden["policy"] == masks[policy], "bound transformation")
        item = {
            "policy": policy,
            "mask": hidden["policy"],
            "scene": seed,
            "common": common,
            "changed": changed,
        }
        for name, trial in zip(CONDITIONS, (base, hidden), strict=True):
            item[name + "_outcome"] = trial["outcome"]
            item[name + "_steps"] = trial["steps"]
            item[name + "_lift"] = "lifted" in trial["events"]
            item[name + "_entry"] = "entered" in trial["events"]
        result.append(item)
    return result


def program(cases):
    counts = Counter()
    for trial in cases:
        for side in CONDITIONS:
            outcome = trial[side + "_outcome"]
            counts[side + "_native"] += outcome == "success"
            counts[side + "_fault"] += outcome in evaluation.ERRORS
            counts[side + "_lift"] += trial[side + "_lift"]
            counts[side + "_entry"] += trial[side + "_entry"]
            counts[side + "_lost"] += outcome == "interrupted"
        left, right = trial["full_outcome"], trial["masked_outcome"]
        require(
            (trial["changed"] is None) == ("interrupted" in (left, right)),
            "complete paired actions",
        )
        both = trial["changed"] is not None
        if both:
            require(
                0 <= trial["common"] <= min(trial["full_steps"], trial["masked_steps"])
                and trial["changed"]
                == (trial["common"] < max(trial["full_steps"], trial["masked_steps"])),
                "action divergence",
            )
            if not trial["changed"]:
                require(
                    (left == "success") == (right == "success")
                    and all(trial["full_" + k] == trial["masked_" + k] for k in ("lift", "entry")),
                    "same actions",
                )
        counts["matched"] += both
        counts["action_change"] += bool(trial["changed"])
        counts["clean_change"] += bool(
            trial["changed"] and left not in evaluation.ERRORS and right not in evaluation.ERRORS
        )
        counts["full_only"] += left == "success" and right != "success"
        counts["masked_only"] += left != "success" and right == "success"
        counts["loss_to_fault"] += left == "success" and right in evaluation.ERRORS
        counts["loss_to_missing"] += left == "success" and right == "interrupted"
        counts["gain_from_missing"] += left == "interrupted" and right == "success"
    counts["net"] = counts["full_native"] - counts["masked_native"]
    return {"assigned": len(cases), **counts}


def sums(items, fields):
    return {f: sum(r[f] for r in items) for f in fields}


def indicators(row):
    return {
        "direct": row["direct"],
        "motion": row["action_change"] > 0,
        "positive": row["net"] > 0,
        "four": row["net"] >= 4,
    }


def coverage(items):
    (selected,) = (r for r in items if r["selected"])
    flags = [indicators(r) for r in items]
    return {
        **{k: selected[k] for k in ("job", "method", "repetition")},
        "slots": len(items),
        **{k: sum(r[k] for r in flags) for k in COVERAGE},
        **{f"selected_{k}": v for k, v in indicators(selected).items()},
        "selected_slot": selected["slot"],
        "best_net": max(r["net"] for r in items),
        "mean_pp": 100 * sum(r["net"] for r in items) / sum(r["assigned"] for r in items),
    }


def paired_blocks(jobs):
    effects = {}
    keyed = {(r["method"], r["repetition"]): r for r in jobs}
    require(
        len(jobs) == len(keyed) == 60
        and set(keyed) == {(k, i) for k in METHODS for i in range(1, 31)},
        "all matched jobs",
    )
    for metric in (*COVERAGE, "mean_pp"):

        def value(method, rep, m=metric):
            v = keyed[method, rep][m]
            return v if m == "mean_pp" else 100 * int(v > 0)

        diffs = [value("phase", i) - value("fresh", i) for i in range(1, 31)]
        effects[metric] = rank_eval.estimate(diffs)
    return effects


def summarize(plan, pairs):
    scenes = plan["panels"][TASK]
    masks = {p["policy"]: p["mask"] for p in plan["proposals"]}
    data = defaultdict(list)
    for r in pairs:
        require(masks.get(r["policy"]) == r["mask"], "policy correspondence")
        data[r["policy"]].append(r)
    require(
        set(data) == set(masks)
        and all([r["scene"] for r in group] == scenes for group in data.values()),
        "program panel",
    )
    totals = {key: program(trials) for key, trials in data.items()}
    fields = list(next(iter(totals.values())))
    slots = []
    by_job = defaultdict(list)
    index = {}
    for proposal in plan["proposals"]:
        row = {**proposal, **totals[proposal["policy"]]}
        require(row["direct"] or (not row["net"] and not row["action_change"]), "identical source")
        slots.append(row)
        by_job[row["job"]].append(row)
        index[row["job"], row["slot"]] = row
    edits = []
    for row in slots:
        if row["allowed"] != "place":
            continue
        parent = index[row["job"], row["anchor"]]
        edits.append(
            {
                **{
                    k: row[k] for k in ("job", "repetition", "slot", "anchor", "origin", "selected")
                },
                **{
                    f"{label}_{side}": r[side + "_native"]
                    for label, r in (("parent", parent), ("child", row))
                    for side in CONDITIONS
                },
                "full_delta": row["full_native"] - parent["full_native"],
                "masked_delta": row["masked_native"] - parent["masked_native"],
                "interaction": row["net"] - parent["net"],
            }
        )
    jobs = [coverage(items) for items in by_job.values()]
    stats = {"differences": paired_blocks(jobs), "methods": {}, "edits": {}}
    for method in METHODS:
        candidates = [r for r in slots if r["method"] == method]
        archives = [r for r in jobs if r["method"] == method]
        calls = [r for r in candidates if r["direct"]]
        stats["methods"][method] = {
            "slots": len(candidates),
            "programs": sums([indicators(r) for r in candidates], COVERAGE),
            "archives": {k: sum(r[k] > 0 for r in archives) for k in COVERAGE},
            "selected": {k: sum(r["selected_" + k] for r in archives) for k in COVERAGE},
            "all": sums(candidates, fields),
            "direct": sums(calls, fields),
            "average": rank_eval.estimate(
                [r["mean_pp"] for r in sorted(archives, key=lambda r: r["repetition"])]
            ),
        }
    for label in ("introduced", "retained", "removed", "absent"):
        subset = [r for r in edits if r["origin"] == label]
        stats["edits"][label] = {
            "count": len(subset),
            "jobs": len({r["job"] for r in subset}),
            **sums(
                subset,
                ("parent_full", "child_full", "parent_masked", "child_masked", "interaction"),
            ),
            "positive": sum(r["interaction"] > 0 for r in subset),
            "negative": sum(r["interaction"] < 0 for r in subset),
        }
    direct = [v for k, v in totals.items() if k != masks[k]]
    stats["unique"] = {
        "count": len(totals),
        "with_call": len(direct),
        "all": sums(totals.values(), fields),
        "direct": sums(direct, fields),
    }
    return stats, slots, edits, jobs


def tables(output, plan, pairs, usage, *, verify=False):
    stats, slots, edits, jobs = summarize(plan, pairs)
    summary = {"study": uptake_plan.ID, "usage": usage, **stats}
    file = output / "summary.json"
    if verify:
        require(json.loads(file.read_text()) == summary, "uptake totals")
    else:
        output.mkdir(parents=True, exist_ok=False)
        diagnostics._json(file, summary)
    for name, group in (("pairs", pairs), ("programs", slots), ("edits", edits), ("jobs", jobs)):
        path = output / f"{name}.csv"
        if verify:
            require(
                rows(path)
                == [{k: "" if v is None else str(v) for k, v in r.items()} for r in group],
                name,
            )
        else:
            diagnostics._csv(path, group)


def verify_tables(source, output):
    plan = logs.read(PLAN)
    usage = json.loads((output / "summary.json").read_text())["usage"]
    race = json.loads((source / "summary.json").read_text())
    require(
        usage["full_seal"] == race["usage"]["seal"]
        and usage["episodes"] == plan["episodes"]
        and usage["requests"] == 0
        and usage["policies"] == len(plan["schedule"]),
        "paired costs",
    )
    visible = [x for x in rows(source / "trials.csv") if x["task"] == TASK]
    pairs = rows(output / "pairs.csv")
    require(len(pairs) == usage["reused"], "all original peg runs")
    for trial, item in zip(visible, pairs, strict=True):
        for k in ("full_steps", "masked_steps", "scene", "common"):
            item[k] = int(item[k]) if item[k] else None
        for k in ("changed", "full_lift", "masked_lift", "full_entry", "masked_entry"):
            item[k] = {"True": True, "False": False, "": None}[item[k]]
        events = json.loads(trial["events"])
        require(
            trial["policy"] == item["policy"]
            and int(trial["scene"]) == item["scene"]
            and trial["outcome"] == item["full_outcome"]
            and int(trial["steps"]) == item["full_steps"]
            and ("lifted" in events) == item["full_lift"]
            and ("entered" in events) == item["full_entry"],
            "same validation execution",
        )
    tables(output, plan, pairs, usage, verify=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "export", "verify"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source", type=Path, default=race_plan.PLAN.parent / "results")
    args = parser.parse_args()
    if bool(args.output) != (args.action != "run"):
        parser.error("Use --output only with export or verify")
    if args.action == "verify":
        verify_tables(args.source, args.output)
        print("Verified archive-wide use of the held-peg estimate.")
        return
    plan = uptake_plan.frozen()
    reference, cases, usage = run(plan, audit=args.action == "export")
    if args.output:
        pairs = measurements(plan, reference, cases)
        tables(args.output, plan, pairs, usage)
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
