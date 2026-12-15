"""Evaluate the frozen frame cue on all search streams and new ToolHang layouts."""

import argparse
import json
from pathlib import Path
from statistics import mean

from collection import pool
from evaluator import simulator as sim
from experiments import records
from search import logs
from study import design, register

from . import cue_plan, cue_replay, rank_eval
from .check_main import require, rows
from .cue_plan import CHOICES, PLAN, ROOT, SEARCH


def leaders(group, counts):
    """The rule sees only the native search score, public signals, progress and slot."""
    items = group["candidates"]

    def key(item):
        return item["successes"], item["progress"], -item["slot"]

    winner = max(items, key=key)
    require(winner["slot"] == group["original"], "original leader")
    require(
        set(counts) == {r["slot"] for r in items}
        and all(type(v) is int and 0 <= v <= 8 for v in counts.values()),
        "public cue counts",
    )

    def changed(item):
        success, progress, order = key(item)
        return success, counts[item["slot"]], progress, order

    other = max(items, key=changed)
    require(winner["successes"] == other["successes"], "no lost native success")
    return {
        "job": group["job"],
        "repetition": group["repetition"],
        "original": {k: winner[k] for k in ("slot", "policy")},
        "alternative": {k: other[k] for k in ("slot", "policy")},
        "changed": winner["policy"] != other["policy"],
        "counts": {str(slot): n for slot, n in counts.items()},
    }


def choices(plan, assignments):
    scenes = design.main_plan()["panels"][sim.TOOLHANG]["search"]
    signals = {
        (r["job"], r["slot"], r["policy"], r["scene"]): r["valid"] and r["tentative"] is not None
        for r in assignments
    }
    require(len(signals) == len(assignments), "one signal per assignment")
    groups = []
    for group in plan["groups"]:
        counts = {
            item["slot"]: sum(
                signals[group["job"], item["slot"], item["policy"], s] for s in scenes
            )
            for item in group["candidates"]
        }
        groups.append(leaders(group, counts))
    return {"plan": logs.digest(plan), "groups": groups}


def search(plan, *, cache=None, output=SEARCH):
    if cache is not None and ROOT.exists() and not CHOICES.exists():
        raise ValueError("Freeze the public ranking before collecting new layouts")
    assignments = cue_replay.audit(
        cue_replay.search_cases(), register.ROOT / "search", cache, output
    )
    result = choices(plan, assignments)
    original = {
        r["job"]: (int(r["slot"]), r["policy"])
        for r in rows(PLAN.parent.parent / "results" / "registered" / "curves.csv")
        if r["task"] == sim.TOOLHANG and r["checkpoint"] == "10"
    }
    require(
        original
        == {r["job"]: (r["original"]["slot"], r["original"]["policy"]) for r in result["groups"]},
        "registered slot-ten leaders",
    )
    file = output / CHOICES.name
    if cache is None:
        require(logs.read(file) == result, "recorded public ranking")
    else:
        logs.write(file, result)
    print("Different sources", sum(g["changed"] for g in result["groups"]), flush=True)
    return result


def run(plan, *, audit):
    lock = register.verify(history=True, runtime=not audit)
    recorded = search(plan)
    commit = register.publication(CHOICES)
    require(register.publication(SEARCH / "samples.json.xz") == commit, "frozen search replay")
    register.git("merge-base", "--is-ancestor", register.publication(PLAN), commit + "^")
    identity = {
        "id": cue_plan.ID,
        "plan": plan,
        "choice_commit": commit,
        "choice_digest": logs.digest(recorded),
        "adapter": pool.implementation(),
        "runner": records.file_hash(Path(__file__)),
        "collector": records.file_hash(Path(rank_eval.__file__)),
        "jobs": plan["schedule"],
        "episodes": plan["episodes"],
    }
    jobs = {j.key: j for j in design.jobs(lock["plan"]) if j.task == sim.TOOLHANG}
    pairs = recorded["groups"]
    return rank_eval.collect(ROOT, identity, jobs, pairs, lock["simulators"], audit=audit)


def compare(plan, pairs, trials):
    scenes = plan["panels"][sim.TOOLHANG]
    records = {(r["policy"], r["scene"]): r for r in trials}
    require(
        len(records) == len(trials)
        and set(records) == {(r["policy"], s) for r in plan["schedule"] for s in scenes},
        "all development trials",
    )
    programs = []
    jobs = []
    for archive, pair in zip(plan["groups"], pairs, strict=True):
        job = archive["job"]
        require(job == pair["job"], "ranking order")
        candidates = {}
        for item in archive["candidates"]:
            policy = item["policy"]
            cases = [records[policy, s] for s in scenes]
            outcomes = rank_eval.measure(sim.TOOLHANG, cases)
            programs.append(
                {
                    "job": job,
                    **item,
                    "tentative": pair["counts"][str(item["slot"])],
                    "original": policy == pair["original"]["policy"],
                    "alternative": policy == pair["alternative"]["policy"],
                    **outcomes,
                }
            )
            candidates[policy] = outcomes
        row = {k: archive[k] for k in ("job", "repetition", "method")}
        row["changed"] = pair["changed"]
        for side in rank_eval.SIDES:
            row[f"{side}_slot"] = pair[side]["slot"]
            outcome = candidates[pair[side]["policy"]]
            row.update({f"{side}_{k}": v for k, v in outcome.items()})
        for metric in rank_eval.OUTCOMES:
            diff = row[f"alternative_{metric}"] - row[f"original_{metric}"]
            row[f"{metric}_delta_pp"] = 100 * diff / len(scenes)
            row[f"max_{metric}"] = max(z[metric] for z in candidates.values())
        jobs.append(row)
    return programs, jobs


def summarize(jobs):
    blocks = [[r for r in jobs if r["repetition"] == i] for i in range(1, 6)]
    require(
        len(jobs) == 25 and all({r["method"] for r in b} == set(design.METHODS) for b in blocks),
        "all five methods in each repetition",
    )
    result = {"changed": sum(r["changed"] for r in jobs)}
    for metric in rank_eval.OUTCOMES:
        groups = [mean(r[f"{metric}_delta_pp"] for r in b) for b in blocks]
        summary = {
            "blocks_pp": groups,
            "effect_pp": mean(groups),
            "any_in_pool": sum(r[f"max_{metric}"] > 0 for r in jobs),
        }
        for side in rank_eval.SIDES:
            counts = [r[f"{side}_{metric}"] for r in jobs]
            summary[side] = sum(counts)
            summary[f"{side}_jobs"] = sum(x > 0 for x in counts)
            summary[f"{side}_missed"] = sum(
                r[f"max_{metric}"] > 0 and not x for x, r in zip(counts, jobs, strict=True)
            )
        result[metric] = summary
    return result


def export(plan, pairs, trials, usage, *, cache, output):
    verify = cache is None
    groups = cue_replay.panel_cases(trials)
    cue_replay.audit(groups, ROOT / "development", cache, output)
    programs, jobs = compare(plan, pairs, trials)
    cue_replay.table(output / "programs.csv", programs, verify=verify)
    cue_replay.table(output / "leaders.csv", jobs, verify=verify)
    cue_replay.table(
        output / "trials.csv",
        [{**r, "events": json.dumps(r["events"], sort_keys=True)} for r in trials],
        verify=verify,
    )
    totals = {"study": cue_plan.ID, "usage": usage, "leaders": summarize(jobs)}
    cue_replay.information(output / "summary.json", totals, verify=verify)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("search", "run", "panel"))
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.stage == "run":
        if args.cache or args.output or args.verify:
            parser.error("Use run alone for simulator collection")
    elif not args.output or bool(args.cache) == args.verify:
        parser.error("Use --output with either --cache for replay or --verify for offline checking")
    plan = cue_plan.frozen()
    if args.stage == "search":
        register.verify(history=True, runtime=not args.verify)
        search(plan, cache=args.cache, output=args.output)
        return
    pairs, trials, usage = run(plan, audit=args.stage == "panel")
    if args.stage == "panel":
        export(plan, pairs, trials, usage, cache=args.cache, output=args.output)
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    main()
