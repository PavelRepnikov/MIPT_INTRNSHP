"""Identify discoveries before selection on a fixed, separate diagnostic panel."""

import argparse
import random
import tempfile
from collections import Counter
from pathlib import Path

from collection import pool
from evaluator import sandbox
from experiments import records
from report import diagnostics, refit_plan, uptake_eval
from search import logs, population
from study import design, register

from . import analysis, probe, protocol

HERE = protocol.HERE / "archive"
CATALOGUE = HERE / "catalogue.json"
PLAN = HERE / "plan.json"
ID = "peg-feedback-archive-v1"
ROOT = protocol.PROJECT / "runs" / ID
ORDER = 2026121611
CAP = 61_440


def inventory(root, job, checkpoints):
    base = root / "search" / job.key
    slots = [
        logs.read(logs.folder(base, slot) / "decision.json") for slot in range(1, job.slots + 1)
    ]
    leaders = set()
    for stop in checkpoints:
        leaders.update(population.archive(slots[:stop], 1, rank_arrivals=True))
    for row in slots:
        if row["status"] != "evaluated":
            continue
        slot = row["slot"]
        _, src = refit_plan.read(root, job.key, slot)
        status, hide = probe.transform(src)
        edit = row.get("edit", {})
        calls = analysis.direct(src)
        new = False
        if calls and edit.get("allowed") == "place":
            previous = slots[edit["anchor"] - 1]
            parent = sandbox.load_source(logs.folder(base, previous["slot"]) / "program.py")
            if sandbox.identifier(parent) != previous["policy"] or previous["slot"] >= slot:
                raise ValueError("Unexpected placement anchor")
            new = not analysis.direct(parent)
        yield {
            "arm": job.condition,
            "rep": job.repetition,
            "job": job.key,
            "slot": slot,
            "operation": row["operation"],
            "anchor": edit.get("anchor"),
            "allowed": edit.get("allowed"),
            "calls": calls,
            "introduced": new,
            "candidate": slot in leaders,
            "full": row["policy"],
            probe.MASK: sandbox.identifier(hide) if hide else None,
            "status": status,
        }


def catalogue():
    study = protocol.verify()
    source = protocol.ROOT
    seal = logs.read(source / "search" / "seal.json")
    if seal["pending"] or any(
        seal[k] != v for k, v in logs.read(source / "search" / "cursor.json").items()
    ):
        raise ValueError("Unsealed search")
    if logs.read(source / "manifest.json")["identity"]["registration"] != logs.digest(study):
        raise ValueError("Unexpected registration")
    plan = study["plan"]
    jobs = list(design.jobs(plan))
    programs = [r for j in jobs for r in inventory(source, j, plan["checkpoints"])]
    return {
        "question": register.publication(HERE / "PLAN.md"),
        "registration": register.publication(protocol.LOCK),
        "code": {
            f.name: records.file_hash(f)
            for f in (Path(__file__), Path(probe.__file__), Path(uptake_eval.__file__))
        },
        "search": seal,
        "scenes": plan["probe_layouts"],
        "jobs": [j.key for j in jobs],
        "programs": programs,
    }


def freeze_catalogue():
    if CATALOGUE.exists() or (protocol.ROOT / "validation").exists() or protocol.SELECTION.exists():
        raise ValueError("Freeze the complete catalogue once before validation")
    protocol.require_clean()
    data = catalogue()
    logs.write(CATALOGUE, data)
    print(len(data["programs"]), "evaluated proposals across", len(data["jobs"]), "jobs")


def verify_catalogue():
    frozen = logs.read(CATALOGUE)
    if catalogue() != frozen:
        raise ValueError("Changed catalogue")
    commit = register.publication(CATALOGUE)
    for k in ("question", "registration"):
        register.git("merge-base", "--is-ancestor", frozen[k], commit + "^")
    if protocol.SELECTION.exists():
        register.git(
            "merge-base", "--is-ancestor", commit, register.publication(protocol.SELECTION) + "^"
        )
    return frozen


def difference(programs, prior):
    """Deduplicate by immutable source. Never condition reuse on any outcome."""
    wanted = {}
    for row in programs:
        for name in ("full", probe.MASK):
            key = row[name]
            if key is not None:
                wanted.setdefault(
                    key,
                    {
                        "job": row["job"],
                        "source_slot": row["slot"],
                        "original": row["full"],
                        "policy": key,
                        "condition": name,
                    },
                )
    shared = {p["policy"] for p in prior}
    if len(shared) != len(prior) or not shared.issubset(wanted):
        raise ValueError("Prior source not in catalogue or repeated")
    fresh = [item for key, item in wanted.items() if key not in shared]
    random.Random(ORDER).shuffle(fresh)
    for i, item in enumerate(fresh, 1):
        item["slot"] = i
    return fresh


def derive():
    frozen = verify_catalogue()
    plan = probe.verify()
    source = probe.ROOT / "development"
    seal = logs.read(source / "seal.json")
    if seal["pending"] or any(seal[k] != v for k, v in logs.read(source / "cursor.json").items()):
        raise ValueError("Unsealed selected-program intervention")
    scenes = frozen["scenes"]
    if scenes != plan["scenes"]:
        raise ValueError("Different diagnostic panels")
    found = {(r["job"], r["slot"]): r["full"] for r in frozen["programs"]}
    for p in plan["programs"]:
        if p["slot"] is not None and found.get((p["job"], p["slot"])) != p["full"]:
            raise ValueError("Selected policy missing from inventory")
    todo = difference(frozen["programs"], plan["schedule"])
    assignments = len(scenes) * len(todo)
    if plan["episodes"] + assignments > CAP:
        raise ValueError("Combined simulator cap exceeded")
    return {
        "study": ID,
        "catalogue": logs.digest(frozen),
        "catalogue_commit": register.publication(CATALOGUE),
        "reuse": seal,
        "prior": register.publication(probe.PLAN),
        "scenes": scenes,
        "reuse_count": plan["episodes"],
        "episodes": assignments,
        "requests": 0,
        "order_seed": ORDER,
        "schedule": todo,
    }


def freeze():
    if PLAN.exists() or ROOT.exists():
        raise FileExistsError("Use the existing allocation")
    protocol.require_clean()
    info = derive()
    logs.write(PLAN, info)
    print(info["reuse_count"], "reused and", info["episodes"], "new assignments")


def verify():
    plan = logs.read(PLAN)
    if derive() != plan:
        raise ValueError("Unexpected source or reservation")
    commit = register.publication(PLAN)
    register.git("merge-base", "--is-ancestor", plan["prior"], commit + "^")
    return plan


def run(*, audit):
    plan = verify()
    study = protocol.verify(runtime=not audit)
    jobs = {j.key: j for j in design.jobs(study["plan"])}
    existing, prior, receipt = probe.run(audit=True)
    if receipt["seal"] != plan["reuse"] or len(prior) != plan["reuse_count"]:
        raise ValueError("Different prior assignments")
    identity = {
        "id": ID,
        "plan": plan,
        "adapter": pool.implementation(),
        "plan_commit": register.publication(PLAN),
    }
    _, cases, usage = probe.collect(
        ROOT,
        identity,
        study,
        jobs,
        audit=audit,
        reference=probe.ROOT / "development" if prior else None,
    )
    return existing, prior, cases, usage


def programs(frozen, schedule, trials, fetch):
    """Reuse all program-layout pairs, including previously lost assignments."""
    plan = {"schedule": schedule, "programs": frozen["programs"], "scenes": frozen["scenes"]}
    data, comparisons = probe.compare(plan, trials, fetch)
    index = {(r["policy"], r["scene"]): r for r in trials}
    tags = ("native", "lift", "entry", "fault", "lost")
    for row in data:
        if row["status"] != "probe":
            for metric in tags:
                value = sum(index[row["full"], s][metric] for s in frozen["scenes"])
                row["full_" + metric] = value
                if row["status"] == "absent":
                    row["hidden_" + metric] = value
            if row["status"] == "absent":
                row.update(changed=0, length_only=0, full_only=0, hidden_only=0, loss_to_fault=0)
        row["original_starts"] = len(frozen["scenes"])
        row["useful"] = bool(row["net"] is not None and row["net"] > 0)
        row["robust_loss"] = row["useful"] and row["net"] > row["hidden_lost"]
        row["robust_fault"] = (
            row["useful"] and row["net"] > row["hidden_lost"] + row["hidden_fault"]
        )
    return data, comparisons


def searches(proposals, jobs, selection):
    result = []
    for job in jobs:
        rows = [r for r in proposals if r["job"] == job.key]
        if len({r["slot"] for r in rows}) != len(rows):
            raise ValueError("Repeated proposal")
        choice = selection[job.key]
        selected = [r for r in rows if r["slot"] == choice["slot"]]
        if choice["slot"] is not None and (
            len(selected) != 1
            or not selected[0]["candidate"]
            or selected[0]["full"] != choice["policy"]
        ):
            raise ValueError("Selected policy missing from validation candidates")
        tag = {
            "arm": job.condition,
            "rep": job.repetition,
            "job": job.key,
            "proposals": len(rows),
            "selected_slot": choice["slot"],
        }

        founders = [r for r in rows if r["slot"] <= design.FOUNDERS]
        leaders = [r for r in rows if r["candidate"]]
        for name, group in (
            ("archive", rows),
            ("founder", founders),
            ("leader", leaders),
            ("selected", selected),
        ):
            tag[name + "_best"] = max((r["full_native"] for r in group), default=0)
            for key, condition in (
                ("one", lambda r: r["full_native"] >= 1),
                ("five", lambda r: r["full_native"] >= 5),
                ("direct", lambda r: r["status"] == "probe"),
                ("motion", lambda r: bool(r["changed"])),
                ("useful", lambda r: r["useful"]),
                ("robust_loss", lambda r: r["robust_loss"]),
                ("robust_fault", lambda r: r["robust_fault"]),
            ):
                earliest = min((r["slot"] for r in group if condition(r)), default=None)
                tag[name + "_" + key] = earliest is not None
                if name == "archive":
                    tag["first_" + key] = earliest
        tag["first_useful_introduced"] = any(
            r["slot"] == tag["first_useful"] and r["introduced"] for r in rows
        )
        tag["any_useful_introduced"] = any(r["useful"] and r["introduced"] for r in rows)
        tag["gap"] = tag["archive_best"] - tag["selected_best"]
        result.append(tag)
    return result


def summarize(rows, proposals, sites):
    arms = {
        arm: sorted((r for r in rows if r["arm"] == arm), key=lambda r: r["rep"])
        for arm in protocol.METHODS
    }
    reps = list(range(1, 1 + len(arms["phase"])))
    if not reps or any([v["rep"] for v in group] != reps for group in arms.values()):
        raise ValueError("Incomplete search cohort")
    metrics = [k for k, v in rows[0].items() if type(v) is bool]
    by_arm = {}
    for arm, group in arms.items():
        slots = [r for r in proposals if r["arm"] == arm]
        by_arm[arm] = {
            "jobs": len(group),
            "programs": len(slots),
            "coverage": dict(Counter(r["status"] for r in slots)),
            "with_interruptions": sum(bool(r["full_lost"] or r["hidden_lost"]) for r in slots),
            "positive_programs": sum(r["useful"] for r in slots),
            "counts": {k: sum(r[k] for r in group) for k in metrics},
            "aggregate_best_wins": {
                key: sum(r[key] for r in group)
                for key in ("archive_best", "founder_best", "leader_best", "selected_best", "gap")
            },
            "positions": sites * len(group),
            "programs_per_job": dict(sorted(Counter(str(r["proposals"]) for r in group).items())),
        }
    pairs = {}
    for a, b in analysis.CONTRASTS:
        values = {}
        for key in metrics:
            x = [r[key] for r in arms[a]]
            y = [r[key] for r in arms[b]]
            values[key] = {
                "difference": sum(x) - sum(y),
                "left_only": sum(i and not j for i, j in zip(x, y, strict=True)),
                "right_only": sum(j and not i for i, j in zip(x, y, strict=True)),
                "both": sum(i and j for i, j in zip(x, y, strict=True)),
                "neither": sum(not i and not j for i, j in zip(x, y, strict=True)),
            }
        pairs[f"{a}-{b}"] = values
    return {"methods": by_arm, "pairs": pairs}


def export(out):
    original, prior, new, usage = run(audit=True)
    frozen = logs.read(CATALOGUE)
    plan = logs.read(PLAN)
    schedule = original["schedule"] + plan["schedule"]
    seen = {r["policy"] for r in original["schedule"]}

    def fetch(item, scene):
        root = probe.ROOT if item["policy"] in seen else ROOT
        return probe.read_episode(item, scene, root)

    trials = [*prior, *new]
    rows, changes = programs(frozen, schedule, trials, fetch)
    for r in trials:
        r["reused"] = r["policy"] in seen
    choices = logs.read(protocol.SELECTION)["programs"]
    groups = searches(rows, design.jobs(protocol.schedule()), choices)
    summary = summarize(groups, rows, len(plan["scenes"]))
    summary.update(usage=usage, reused=len(prior), distinct=len(schedule), plan=logs.digest(plan))
    out.mkdir(parents=True)
    for name, entries in (
        ("programs", rows),
        ("motions", changes),
        ("runs", groups),
        ("trials", trials),
    ):
        if entries:
            diagnostics._csv(out / f"{name}.csv", entries)
    diagnostics._json(out / "summary.json", summary)
    print(
        "Verified",
        len(groups),
        "jobs,",
        len(rows),
        "programs and",
        len(trials),
        "distinct assignments",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("catalogue", "verify-catalogue", "freeze", "verify", "run", "export", "check"),
    )
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.action == "catalogue":
        freeze_catalogue()
    elif args.action == "verify-catalogue":
        print(len(verify_catalogue()["programs"]), "verified proposals")
    elif args.action == "freeze":
        freeze()
    elif args.action == "verify":
        print(verify()["episodes"], "new diagnostic assignments")
    elif args.action == "run":
        print(run(audit=False)[-1]["counts"])
    elif args.action == "export":
        export(args.out)
    else:
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "archive"
            export(folder)
            same_directory(args.out, folder)


if __name__ == "__main__":
    main()
