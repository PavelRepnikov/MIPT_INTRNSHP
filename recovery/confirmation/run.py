"""Evaluate the four fixed programs with no model requests or retries."""

from contextlib import closing, nullcontext

from collection import pool
from experiments import records
from search import logs
from study import register, workflow
from study.ledger import Journal

from .. import collect
from .. import protocol as p
from ..protocol import require
from ..subsets.run import Experiment
from ..transfer import design as transfer
from ..transfer.run import prior_layouts
from . import design as d


def exclusions():
    # The only data read from the separate transfer experiment are the physical fingerprints.
    previous = transfer.RECEIPTS[1]
    sealed = register.publication(previous)
    register.git("merge-base", "--is-ancestor", register.publication(d.LOCK), sealed + "^")
    layouts = logs.read(previous)["data"]["layouts"]
    require(len(layouts) == len(set(layouts)) == transfer.N and None not in layouts, "prior panel")
    return sealed, prior_layouts().union(layouts)


def evaluate(runner, plan, programs):
    scenes = plan["scenes"]
    for role in plan["order"]:
        runner.execute(d.SLOT, role, programs[role], scenes)
        if not runner.journal.readonly:
            print("test blocks", len(runner.jobs), "of", len(d.ROLES), flush=True)
    require(len(runner.layouts) == len(set(runner.layouts.values())) == d.N, "unique case layouts")
    return {
        "scenes": scenes,
        "layouts": [runner.layouts[s] for s in scenes],
        "positions": d.N * len(d.ROLES),
        "jobs": runner.jobs,
    }


def run(*, audit):
    identity = d.identity(runtime=not audit)
    if not audit:
        require(not d.ASSESSMENT.exists(), "case already published")
    previous, blocked = exclusions()
    programs = d.policies()
    manifest = workflow._open(d.ROOT, identity, not audit)
    require(manifest["machine"] == logs.read(p.LOCK)["hardware"], "machine")
    register.git("merge-base", "--is-ancestor", previous, manifest["revision"])
    register.git("merge-base", "--is-ancestor", manifest["revision"], "HEAD")
    binding = logs.digest(manifest)
    with logs.locked(d.ROOT):
        journal = Journal(d.ROOT / "test", binding, readonly=audit)
        timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
        with timer as clock:
            checkpoint = clock.checkpoint if clock else None
            with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
                runner = Experiment(journal, trials, None)
                runner.excluded = blocked
                result = evaluate(runner, d.schedule(), programs)
            result["executions"] = dict(trials.counts)
            result["dispatch"] = collect.dispatch(d.ROOT, "test", None, result["scenes"])
            require(
                result["dispatch"].get("confirmed", 0) == trials.counts["episodes"]
                and trials.counts["episodes"] + trials.counts["lost_attempts"]
                == result["positions"],
                "case coverage",
            )
        result["timing"] = logs.read(journal.path / "timing.json")
        require(not result["timing"]["running"], "timer")
        receipt = {
            "study": d.ID,
            "stage": "test",
            "previous": binding,
            "seal": journal.finish(result),
            "data": result,
        }
        if not audit and not d.ASSESSMENT.exists():
            logs.write(d.ASSESSMENT, receipt)
        require(logs.read(d.ASSESSMENT) == receipt, "case receipt")
        if audit:
            publication = register.publication(d.ASSESSMENT)
            register.git("merge-base", "--is-ancestor", manifest["revision"], publication + "^")
        return receipt
