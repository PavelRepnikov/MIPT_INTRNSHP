"""Freeze a validation-based deployment rule and score its fixed programs on new layouts."""

import argparse
import json
import random
import tempfile
from pathlib import Path

from collection import pool
from experiments import records
from report import diagnostics, rank_eval, refit_eval, refit_plan
from search import logs
from study import design, register

from . import allocate, census, mixture, pooling, probe, protocol

ID = "peg-deployment-v1"
ROOT = protocol.PROJECT / "runs" / ID
HERE = protocol.HERE / "deployment"
PLAN = HERE / "plan.json"
SPEC = HERE / "PLAN.md"
SEED, ORDER, BOOTSTRAP = 2026121612, 2026121613, 2026121614
SIZES = (1, 4)
STARTS = 128


def layouts():
    prior = protocol.schedule()
    used = protocol.excluded()
    used.update(g["seed"] for g in prior["groups"])
    used.update(prior["probe_layouts"])
    for panel in prior["panels"].values():
        for seeds in panel.values():
            used.update(seeds)
    rng = random.Random(SEED)
    values = []
    while len(values) < STARTS:
        scene = rng.randrange(1_000_000, 2**31)
        if scene not in used:
            used.add(scene)
            values.append(scene)
    return values


def inputs(rows):
    scores = {(r["rep"], r["arm"]): r["score"] for r in rows}
    routes = {(r["rep"], r["arm"]): r["route"] for r in rows if r["arm"] in mixture.EDITS}
    if len(scores) != len(rows):
        raise ValueError("Repeated continuation")
    return scores, routes


def prepare(selected, choices):
    """No fields from assessment, masking, or archive outcomes enter the plan."""
    route = {(r["rep"], r["arm"]): r["choice"] for r in choices}
    rows, unique = [], {}
    for item in selected:
        row = {k: item[k] for k in ("rep", "arm", "job", "score", "policy", "slot")}
        key = row["rep"], row["arm"]
        row["route"] = route.get(key)
        rows.append(row)
        policy = row["policy"]
        if (row["slot"] is None) != (policy is None) or (row["score"] == -1) != (policy is None):
            raise ValueError("Missing or inconsistent continuation")
        if policy:
            unique.setdefault(
                policy,
                {
                    "job": row["job"],
                    "source_slot": row["slot"],
                    "policy": policy,
                    "original": policy,
                    "condition": "full",
                },
            )
    scores, routes = inputs(rows)
    if routes != route or len(choices) != len(routes):
        raise ValueError("Incomplete continuation choices")
    for n in SIZES:
        picked, entered = mixture.distribution(scores, routes, n)
        for row, frozen in zip(rows, selected, strict=True):
            key = row["rep"], row["arm"]
            if str(picked[row["arm"]][key]) != frozen[f"weight_{n}"]:
                raise ValueError("Changed original validation priority")
            for name, mapping in (("chosen", picked), ("charged", entered)):
                row[f"{name}_{n}"] = {
                    k: str(mapping[k][key]) for k in mixture.RULES if key in mapping[k]
                }
    schedule = list(unique.values())
    random.Random(ORDER).shuffle(schedule)
    for i, item in enumerate(schedule, 1):
        item["slot"] = i
    return rows, schedule


def derive():
    selected, choices = pooling.verify()["rows"], allocate.verify()["choices"]
    rows, schedule = prepare(selected, choices)
    if len(schedule) != 78 or len(rows) != 120:
        raise ValueError("Unexpected deployment scope")
    for arm in mixture.EDITS:
        if sum(r["route"] == arm for r in rows) != 23:
            raise ValueError("Unexpected treatment mix")
    return {
        "study": ID,
        "question": register.publication(SPEC),
        "sources": {
            p.relative_to(protocol.PROJECT).as_posix(): register.publication(p)
            for p in (protocol.LOCK, allocate.LOCK, protocol.SELECTION, pooling.LOCK, census.PLAN)
        },
        "code": {
            p.relative_to(protocol.PROJECT).as_posix(): records.file_hash(p)
            for p in (
                Path(__file__),
                Path(mixture.__file__),
                protocol.HERE / "deployment_results.py",
                Path(probe.__file__),
                Path(refit_eval.__file__),
                Path(refit_plan.__file__),
                Path(rank_eval.__file__),
            )
        },
        "layout_seed": SEED,
        "order_seed": ORDER,
        "bootstrap_seed": BOOTSTRAP,
        "draws": 10_000,
        "scenes": layouts(),
        "sizes": list(SIZES),
        "probabilities": rows,
        "schedule": schedule,
        "requests": 0,
        "episodes": len(schedule) * STARTS,
    }


def freeze():
    if ROOT.exists() or PLAN.exists():
        raise FileExistsError("Use the existing allocation")
    protocol.require_clean()
    data = derive()
    logs.write(PLAN, data)
    return data


def verify():
    data = logs.read(PLAN)
    if data != derive():
        raise ValueError("The deployment decision changed")
    commit = register.publication(PLAN)
    for ref in [data["question"], *data["sources"].values()]:
        register.git("merge-base", "--is-ancestor", ref, commit + "^")
    return data


def run(*, audit):
    plan = verify()
    study = protocol.verify(runtime=not audit)
    # Require the original diagnostic stage to be sealed before another GPU job.
    previous = census.ROOT / "development"
    seal = logs.read(previous / "seal.json")
    if seal["pending"] or any(seal[k] != v for k, v in logs.read(previous / "cursor.json").items()):
        raise ValueError("Unsealed archive diagnostics")
    jobs = {j.key: j for j in design.jobs(study["plan"])}
    identity = {
        "id": ID,
        "plan": plan,
        "adapter": pool.implementation(),
        "plan_commit": register.publication(PLAN),
        "archive_seal": seal,
    }
    return probe.collect(ROOT, identity, study, jobs, audit=audit)


def pick(seed):
    """Draw four distinct search histories without looking at their deployment outcomes."""
    data = verify()
    options = data["probabilities"]
    scores, routes = inputs(options)
    rng = random.Random(seed)
    reps = rng.sample(sorted({i for i, _ in scores}), 4)
    winner = mixture.select(reps, scores, routes, rng)
    by_key = {(r["rep"], r["arm"]): r for r in options}
    return {
        "seed": seed,
        "continuations": [
            {"rep": i, "arm": routes[i, "wrist"], "validation": scores[i, routes[i, "wrist"]]}
            for i in reps
        ],
        "chosen": {k: by_key[winner][k] for k in ("job", "slot", "policy")},
    }


def export(out):
    from . import deployment_results as results

    plan, cases, usage = run(audit=True)
    stats, contributions, differences, by_scene = results.tables(plan, cases, protocol.HERE)
    out.mkdir(parents=True)
    for name, rows in (
        ("trials", cases),
        ("contributions", contributions),
        ("omissions", differences),
        ("layouts", by_scene),
    ):
        diagnostics._csv(out / (name + ".csv"), rows)
    diagnostics._json(out / "summary.json", {**stats, "plan": logs.digest(plan), "usage": usage})
    print(len(cases), "new deployment assignments")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "pick", "run", "export", "check"))
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.action == "pick":
        print(json.dumps(pick(args.seed), indent=2))
    elif args.action == "run":
        print(run(audit=False)[2]["counts"])
    elif args.action == "export":
        export(args.out)
    elif args.action == "check":
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "deployment"
            export(folder)
            same_directory(args.out, folder)
    else:
        info = freeze() if args.action == "freeze" else verify()
        print(len(info["schedule"]), "sources and", info["episodes"], "separate assignments")


if __name__ == "__main__":
    main()
