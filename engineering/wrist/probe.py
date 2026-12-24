"""Paired removal of direct wrist estimates on the reserved diagnostic layouts."""

import argparse
import random
import tempfile
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path

from collection import pool
from evaluator import sandbox
from experiments import records
from report import diagnostics, rank_eval, refit_eval, refit_plan
from search import logs
from study import design, register
from study.ledger import Journal
from study.rollouts import Trials

from . import analysis, protocol

ID = "peg-feedback-removal-v1"
ROOT = protocol.PROJECT / "runs" / ID
HERE = protocol.HERE / "probe"
PLAN = HERE / "plan.json"
MASK = "hide_peg"
ORDER = 2026121610


def transform(source):
    """Reuse the previous AST intervention unchanged. Never execute source on the host."""
    count = analysis.direct(source)
    if not count:
        return "absent", None
    try:
        hidden = refit_plan.variants(source)[MASK]
    except (SyntaxError, ValueError):
        return "unsupported", None
    if (
        hidden == source
        or refit_plan.other_functions(hidden) != refit_plan.other_functions(source)
        or analysis.direct(hidden) != count
    ):
        raise ValueError("Invalid transformation")
    return "probe", hidden


def build(jobs, choices, fetch):
    programs, unique = [], {}
    for job in jobs:
        selection = choices[job.key]
        slot = selection["slot"]
        row = {
            "job": job.key,
            "rep": job.repetition,
            "arm": job.condition,
            "slot": slot,
            "full": selection["policy"],
            MASK: None,
            "status": "empty",
            "calls": 0,
        }
        programs.append(row)
        if slot is None:
            if row["full"] is not None:
                raise ValueError("Missing selected slot")
            continue
        source = fetch(job.key, slot)
        if sandbox.identifier(source) != row["full"]:
            raise ValueError("Different selected source")
        row["calls"] = analysis.direct(source)
        row["status"], hidden = transform(source)
        if hidden is None:
            continue
        row[MASK] = sandbox.identifier(hidden)
        for condition in ("full", MASK):
            policy = row[condition]
            unique.setdefault(
                policy,
                {
                    "job": job.key,
                    "original": row["full"],
                    "source_slot": slot,
                    "condition": condition,
                    "policy": policy,
                },
            )
    if len(choices) != len(programs) or len({p["job"] for p in programs}) != len(programs):
        raise ValueError("Incomplete panel of choices")
    schedule = list(unique.values())
    random.Random(ORDER).shuffle(schedule)
    for i, item in enumerate(schedule, 1):
        item["slot"] = i
    return programs, schedule


def derive():
    study = protocol.verify()
    plan = study["plan"]
    source = protocol.ROOT
    selection = logs.read(source / "selection.json")
    commit = protocol.selection(selection)
    if selection["registration"] != logs.digest(study):
        raise ValueError("Selection belongs to another study")
    seal = logs.read(source / "test" / "seal.json")
    if seal["pending"] or any(
        seal[k] != v for k, v in logs.read(source / "test" / "cursor.json").items()
    ):
        raise ValueError("Unsealed assessment")
    programs, schedule = build(
        design.jobs(plan),
        selection["programs"],
        lambda job, slot: refit_plan.read(source, job, slot)[1],
    )
    scenes = plan["probe_layouts"]
    if len(schedule) * len(scenes) > plan["probe_cap"]:
        raise ValueError("Excessive probe budget")
    return {
        "study": ID,
        "registration": register.publication(protocol.LOCK),
        "selection": commit,
        "assessment_seal": seal,
        "code": {
            f.relative_to(protocol.PROJECT).as_posix(): records.file_hash(f)
            for f in (
                Path(__file__),
                Path(rank_eval.__file__),
                Path(refit_eval.__file__),
                Path(refit_plan.__file__),
            )
        },
        "programs": programs,
        "schedule": schedule,
        "order_seed": ORDER,
        "scenes": scenes,
        "episodes": len(scenes) * len(schedule),
        "requests": 0,
    }


def freeze():
    if ROOT.exists() or PLAN.exists():
        raise FileExistsError("Use the existing removal plan")
    protocol.require_clean()
    data = derive()
    PLAN.parent.mkdir(exist_ok=True)
    logs.write(PLAN, data)
    return data


def verify():
    plan = logs.read(PLAN)
    if derive() != plan:
        raise ValueError("Different probe policy or allocation")
    commit = register.publication(PLAN)
    register.git("merge-base", "--is-ancestor", plan["selection"], commit + "^")
    return plan


def run(*, audit):
    plan = verify()
    study = protocol.verify(runtime=not audit)
    jobs = {j.key: j for j in design.jobs(study["plan"])}
    identity = {
        "id": ID,
        "plan": plan,
        "adapter": pool.implementation(),
        "plan_commit": register.publication(PLAN),
    }
    return collect(ROOT, identity, study, jobs, audit=audit)


def source(item):
    if item["condition"] == MASK:
        return refit_eval.intervention(protocol.ROOT, item)
    if item["condition"] != "full" or item["original"] != item["policy"]:
        raise ValueError("Unexpected probe condition")
    decision, program = refit_plan.read(protocol.ROOT, item["job"], item["source_slot"])
    if decision["policy"] != item["policy"]:
        raise ValueError("Different original program")
    return program


def collect(root, identity, study, jobs, *, audit, reference=None):
    """Run a precommitted list of distinct programs and check their dispatch ledger."""
    plan = identity["plan"]
    if root.resolve() in (protocol.ROOT.resolve(), register.ROOT.resolve()):
        raise ValueError("Use a separate development directory")
    if not root.exists():
        if audit:
            raise FileNotFoundError(root)
        root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
            directory = Path(tmp) / "new"
            directory.mkdir()
            logs.write(
                directory / "manifest.json",
                {
                    "identity": identity,
                    "created": records.now(),
                    "revision": register.git("rev-parse", "HEAD").decode().strip(),
                },
            )
            directory.rename(root)
    with logs.locked(root):
        manifest = logs.read(root / "manifest.json")
        if manifest["identity"] != identity:
            raise ValueError("Different diagnostic manifest")
        stage = root / "development"
        journal = Journal(stage, logs.digest(manifest), readonly=audit)
        if reference is not None:
            from report.uptake_eval import match_resets

            match_resets(reference, journal, plan["scenes"])
        timer = nullcontext() if journal.readonly else records.ActiveTimer(stage)
        executor = Trials if journal.readonly else pool.SceneTrials
        cases = []
        with (
            timer as clock,
            closing(
                executor(journal, study["simulators"], clock.checkpoint if clock else None)
            ) as trials,
        ):
            for item in plan["schedule"]:
                job = jobs[item["job"]]
                src = source(item)
                path = stage / job.key / str(item["slot"])
                rows = trials.score(path, job, plan["scenes"], src)
                rank_eval._validate_dispatch(root, item, plan["scenes"])
                cases.extend(refit_eval.compact(item, r, path) for r in rows)
                if not journal.readonly:
                    print(identity["id"], item["slot"], "of", len(plan["schedule"]), flush=True)
        timing = logs.read(stage / "timing.json")
        counts = trials.counts
        if (
            timing["running"]
            or len(cases) != plan["episodes"]
            or counts["episodes"] + counts["lost_attempts"] != plan["episodes"]
        ):
            raise ValueError("Incomplete removal check")
        stats = {"timing": timing, "counts": dict(counts)}
        seal = journal.finish({"cases": cases, **stats})
    return plan, cases, {**stats, "seal": seal, "episodes": len(cases), "requests": 0}


def commands(a, b):
    if (
        a["state_hashes"][0] != b["state_hashes"][0]
        or a["reset_sensor_hash"] != b["reset_sensor_hash"]
    ):
        raise ValueError("Removal changed the reset")
    x, y = a["actions"], b["actions"]
    n = min(len(x), len(y))
    first = next((i for i in range(n) if x[i] != y[i]), None)
    prefix = n if first is None else first
    if a["state_hashes"][: prefix + 1] != b["state_hashes"][: prefix + 1]:
        raise ValueError("Inconsistent state prefix")
    return first, first is None and len(x) != len(y)


def read_episode(item, scene, root=ROOT):
    path = root / "development" / item["job"] / str(item["slot"]) / f"{scene}.json"
    trace = logs.read(path)
    if trace["policy"] != item["policy"] or trace["episode"]["seed"] != scene:
        raise ValueError("Different command trace")
    return trace["episode"]


def compare(plan, cases, fetch=read_episode):
    items = {r["policy"]: r for r in plan["schedule"]}
    table = {(r["policy"], r["scene"]): r for r in cases}
    scenes = plan["scenes"]
    if (
        len(table) != len(cases)
        or len(items) != len(plan["schedule"])
        or len(set(scenes)) != len(scenes)
        or set(table) != {(p, s) for p in items for s in scenes}
    ):
        raise ValueError("Unexpected probe coverage")
    programs, comparisons = [], []
    for row in plan["programs"]:
        values = Counter()
        if row["status"] == "probe":
            for scene in scenes:
                x, y = row["full"], row[MASK]
                a, b = table[x, scene], table[y, scene]
                first, only = None, False
                if not a["lost"] and not b["lost"]:
                    first, only = commands(fetch(items[x], scene), fetch(items[y], scene))
                comparisons.append(
                    {
                        "job": row["job"],
                        "arm": row["arm"],
                        "rep": row["rep"],
                        "slot": row["slot"],
                        "scene": scene,
                        "full": a["outcome"],
                        "hidden": b["outcome"],
                        "first_change": first,
                        "length_only": only,
                        "full_lift": a["lift"],
                        "hidden_lift": b["lift"],
                    }
                )
                for name, val in (("full", a), ("hidden", b)):
                    for key in ("native", "lift", "entry", "fault", "lost"):
                        values[name + "_" + key] += int(val[key])
                values["full_only"] += int(a["native"] and not b["native"])
                values["hidden_only"] += int(b["native"] and not a["native"])
                values["loss_to_fault"] += int(a["native"] and b["fault"])
                values["changed"] += int(first is not None)
                values["length_only"] += int(only)
        target = row["status"] == "probe"
        metrics = [
            name + "_" + k
            for name in ("full", "hidden")
            for k in ("native", "lift", "entry", "fault", "lost")
        ]
        programs.append(
            {
                **row,
                "assigned_per_side": len(scenes) if target else 0,
                **{
                    k: values[k] if target else None
                    for k in (
                        *metrics,
                        "full_only",
                        "hidden_only",
                        "loss_to_fault",
                        "changed",
                        "length_only",
                    )
                },
                "net": None
                if row["status"] == "unsupported"
                else values["full_only"] - values["hidden_only"],
            }
        )
    return programs, comparisons


def summarize(rows, n):
    result = {}
    for arm in protocol.METHODS:
        available = [r for r in rows if r["arm"] == arm]
        if not available:
            continue
        probes = [r for r in available if r["status"] == "probe"]
        missing = sum(r["net"] is None for r in available)
        diff = sum(r["net"] or 0 for r in available)
        totals = {
            k: sum(r[k] for r in probes)
            for k in (
                "full_native",
                "hidden_native",
                "full_lift",
                "hidden_lift",
                "full_entry",
                "hidden_entry",
                "full_fault",
                "hidden_fault",
                "full_lost",
                "hidden_lost",
                "full_only",
                "hidden_only",
                "changed",
                "length_only",
                "loss_to_fault",
            )
        }
        scale = 100 / (n * len(available))
        result[arm] = {
            "runs": len(available),
            "counts": dict(Counter(r["status"] for r in available)),
            "targeted_positions": n * len(probes),
            **totals,
            "positive": sum(r["net"] > 0 for r in probes),
            "negative": sum(r["net"] < 0 for r in probes),
            "changed_programs": sum(r["changed"] > 0 for r in probes),
            "effect_pp": None if missing else scale * diff,
            "bounds_pp": [
                scale * (diff - totals["hidden_lost"] - n * missing),
                scale * (diff + totals["full_lost"] + n * missing),
            ],
        }
    return result


def export(out):
    plan, cases, usage = run(audit=True)
    rows, comparisons = compare(plan, cases)
    out.mkdir(parents=True)
    for name, data in (("programs", rows), ("comparisons", comparisons), ("trials", cases)):
        if data:
            diagnostics._csv(out / f"{name}.csv", data)
    diagnostics._json(
        out / "summary.json",
        {
            "usage": usage,
            "methods": summarize(rows, len(plan["scenes"])),
            "plan": logs.digest(plan),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "run", "export", "check"))
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.action == "run":
        print(run(audit=False)[2]["counts"])
    elif args.action == "export":
        export(args.out)
    elif args.action == "check":
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "probe"
            export(folder)
            same_directory(args.out, folder)
    else:
        plan = freeze() if args.action == "freeze" else verify()
        print(
            len(plan["programs"]),
            "selections,",
            len(plan["schedule"]),
            "sources,",
            plan["episodes"],
            "diagnostic assignments",
        )


if __name__ == "__main__":
    main()
