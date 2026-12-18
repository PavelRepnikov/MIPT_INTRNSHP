"""Evaluate the three controllers on new matched starts using the registered evaluator."""

from contextlib import closing, nullcontext

from collection import pool
from experiments import records
from recovery import collect
from recovery import protocol as p
from recovery.protocol import require
from recovery.subsets.run import Experiment
from search import logs
from study import register, workflow
from study.ledger import Journal

from .. import common
from . import design as d


def evaluate(experiment, plan, sources):
    scenes = plan["scenes"]
    for role in plan["order"]:
        experiment.execute(d.SLOT, role, sources[role], scenes)
        if not experiment.journal.readonly:
            print("Program blocks", len(experiment.jobs), "of", len(d.ROLES), flush=True)
    require(
        len(experiment.layouts) == len(set(experiment.layouts.values())), "unique fixed layouts"
    )
    return {
        "scenes": scenes,
        "layouts": [experiment.layouts.get(x) for x in scenes],
        "positions": d.N * len(d.ROLES),
        "jobs": experiment.jobs,
    }


def run(*, audit):
    identity = d.identity(runtime=not audit)
    if not audit:
        require(not d.ASSESSMENT.exists(), "fixed case already published")
    manifest = workflow._open(d.ROOT, identity, not audit)
    require(manifest["machine"] == logs.read(p.LOCK)["hardware"], "machine")
    register.git("merge-base", "--is-ancestor", identity["commit"], manifest["revision"])
    register.git("merge-base", "--is-ancestor", manifest["revision"], "HEAD")
    binding = logs.digest(manifest)
    sources = d.policies()
    plan = d.schedule()
    with logs.locked(d.ROOT):
        journal = Journal(d.ROOT / "test", binding, readonly=audit)
        timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
        with timer as clock:
            checkpoint = clock.checkpoint if clock else None
            with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
                experiment = Experiment(journal, trials, None)
                experiment.excluded = common.previous_layouts()
                data = evaluate(experiment, plan, sources)
            data["executions"] = dict(trials.counts)
            data["dispatch"] = collect.dispatch(d.ROOT, "test", None, data["scenes"])
            require(
                data["dispatch"].get("confirmed", 0) == trials.counts["episodes"]
                and trials.counts["episodes"] + trials.counts["lost_attempts"] == data["positions"],
                "fixed coverage",
            )
        data["timing"] = logs.read(journal.path / "timing.json")
        require(not data["timing"]["running"], "finished clock")
        result = {
            "study": d.ID,
            "stage": "test",
            "previous": binding,
            "seal": journal.finish(data),
            "data": data,
        }
        if not audit and not d.ASSESSMENT.exists():
            logs.write(d.ASSESSMENT, result)
        require(logs.read(d.ASSESSMENT) == result, "fixed receipt")
        if audit:
            publication = register.publication(d.ASSESSMENT)
            register.git("merge-base", "--is-ancestor", manifest["revision"], publication + "^")
        return result
