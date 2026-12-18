"""Run or audit both preservation stages with the existing isolated scene scheduler."""

import random
from contextlib import closing, nullcontext
from functools import cache

from collection import pool
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs
from study import register, workflow
from study.ledger import Journal

from .. import collect, panels
from .. import protocol as p
from ..protocol import require
from ..subsets import design as phases
from ..subsets import run as subsets
from . import design as d
from . import inputs


def donors():
    """Index by pair number in the frozen 48-pair order, retaining the actual draft slot."""
    pairs = logs.read(p.receipt("parents"))["data"]["pairs"]
    require(len(pairs) == 48, "donor pool")
    result = {}
    for pair, row in enumerate(pairs, 1):
        for arm in d.ARMS:
            proposal, source = subsets.original(row["slot"], "parent" if arm == "draft" else arm)
            if arm == "draft":
                require(row["policy"] == proposal["policy"], "donor address")
            result[pair, arm] = row["slot"], proposal["policy"], source
    return result


def screen_one(slot, recipient, library, priorities, execute):
    """Deduplicate exact program bytes within this recipient across the four conditions."""
    info = recipient.info
    scenes = info["scenes"]
    policies = {info["policy"]: "policy000"}
    outcomes = {"policy000": execute(slot, "policy000", recipient.controller.source, scenes)}
    require(outcomes["policy000"] == info["outcomes"], "historical validation reproduction")

    @cache
    def candidate(name, raw):
        try:
            return d.replace(recipient.controller, name, raw), ""
        except ValueError as exc:
            return None, str(exc)[:180]

    rows = []
    for priority, (pair, name) in enumerate(priorities, 1):
        for arm in d.ARMS:
            draft, donor, source = library[pair, arm]
            status, reason, policy = "unavailable", "", None
            if source:
                status = "unchanged"
                syntax = source.phases[name]["hash"]
                if syntax != recipient.controller.phases[name]["hash"]:
                    modified, reason = candidate(name, d.definition(source, name))
                    status = "invalid"
                    if modified:
                        require(modified.phases[name]["hash"] == syntax, "transferred syntax")
                        status, policy = "accepted", sandbox.identifier(modified.source)
                        if policy not in policies:
                            role = policies[policy] = f"policy{len(policies):03d}"
                            outcomes[role] = execute(slot, role, modified.source, scenes)
            rows.append(
                {
                    "priority": priority,
                    "pair": pair,
                    "draft": draft,
                    "arm": arm,
                    "donor": donor,
                    "function": name,
                    "status": status,
                    "reason": reason,
                    "policy": policy,
                    "name": policies.get(policy),
                }
            )
    return {
        "slot": slot,
        "study": info["study"],
        "policy": info["policy"],
        "rows": rows,
        "selected": d.select(rows, outcomes),
    }


def prior_layouts():
    used = panels.prior_layouts()
    used.update(r["layout"] for r in logs.read(p.receipt("survey"))["data"]["measurements"])
    for path in (p.receipt("test"), phases.RECEIPTS[1]):
        used.update(logs.read(path)["data"]["layouts"])
    require(None not in used, "known earlier layouts")
    return used


class Experiment(subsets.Experiment):
    def screen(self, recipients):
        library = donors()
        rng = random.Random(d.SEEDS["priority"])
        decisions = []
        for slot, recipient in enumerate(recipients, 1):
            for scene, frame in recipient.frames.items():
                self.journal.program(self.journal.path / sim.PEG / "starts" / f"{scene}.bin", frame)
            decision = screen_one(slot, recipient, library, d.priority(rng), self.execute)
            self.positions += d.M * (1 + len(decision["rows"]))
            decisions.append(decision)
        return {"decisions": decisions, "panels": self.survey["panels"]}

    def fresh(self, screen):
        self.excluded = prior_layouts()
        rng = random.Random(d.SEEDS["order"])
        scenes = d.scenes()
        assignments = []
        for decision in screen["decisions"]:
            slot = decision["slot"]
            entries, order = d.order(decision, rng)
            sources = {r["policy"]: r["name"] for r in decision["rows"] if r["policy"]}
            sources[decision["policy"]] = "policy000"
            self.positions += len(entries) * len(scenes)
            for i, policy in enumerate(order):
                file = self.journal.path.parent / "screen" / collect.key(slot, sources[policy])
                data = sandbox.load_source(file / "program.py")
                require(sandbox.identifier(data) == policy, "selected deployment")
                self.execute(slot, f"policy{i:02d}", data, scenes)
            assignments.append({"slot": slot, "entries": entries, "order": order})
        require(len(self.layouts) == len(set(self.layouts.values())) == d.N, "unique fresh layouts")
        return {
            "scenes": scenes,
            "layouts": [self.layouts[s] for s in scenes],
            "assignments": assignments,
        }

    def execute(self, slot, name, data, scenes):
        outcomes = super().execute(slot, name, data, scenes)
        stage = self.journal.path.name
        if not self.journal.readonly and (
            stage == "test" or len(self.jobs) % 10 == 0 or name == "policy000"
        ):
            print(stage, "recipient", slot, "sources", len(self.jobs), flush=True)
        return outcomes


def stage_run(name, binding, identity, recipients, screen, *, audit):
    survey = {"panels": [r.info["scenes"] for r in recipients], "assignments": [0, 1]}
    journal = Journal(d.ROOT / name, binding, readonly=audit)
    timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
    with timer as clock:
        checkpoint = clock.checkpoint if clock else None
        with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
            study = Experiment(journal, trials, survey)
            result = study.screen(recipients) if name == "screen" else study.fresh(screen)
        result["jobs"] = study.jobs
        result["positions"] = study.positions
        result["executions"] = dict(trials.counts)
        result["dispatch"] = collect.dispatch(d.ROOT, name, survey, result.get("scenes", []))
        require(
            study.positions == d.BUDGET[name]
            and result["dispatch"].get("confirmed", 0) == trials.counts["episodes"],
            "assigned and executed coverage",
        )
    result["timing"] = logs.read(journal.path / "timing.json")
    require(not result["timing"]["running"], "timer")
    return {
        "study": d.ID,
        "stage": name,
        "previous": binding,
        "seal": journal.finish(result),
        "data": result,
    }


def run(target, *, audit):
    require(target in d.STAGES, "stage")
    sources = inputs.load()
    identity = d.identity(runtime=not audit, sources=sources)
    if not audit:
        require(not d.RECEIPTS[d.STAGES.index(target)].exists(), "stage already published")
    collect.run("repairs", audit=True)
    manifest = workflow._open(d.ROOT, identity, target == "screen" and not audit)
    require(manifest["machine"] == logs.read(p.LOCK)["hardware"], "machine")
    prior = manifest["revision"]
    register.git("merge-base", "--is-ancestor", identity["commit"], prior)
    register.git("merge-base", "--is-ancestor", prior, "HEAD")
    binding, screen = logs.digest(manifest), None
    with logs.locked(d.ROOT):
        for name, file in zip(d.STAGES, d.RECEIPTS, strict=True):
            readonly = audit or name != target
            result = stage_run(name, binding, identity, sources[1], screen, audit=readonly)
            if not readonly and not file.exists():
                logs.write(file, result)
            require(logs.read(file) == result, "transfer receipt")
            if readonly:
                next_revision = register.publication(file)
                register.git("merge-base", "--is-ancestor", prior, next_revision + "^")
                prior = next_revision
            if name == target:
                return result
            screen, binding = result["data"], logs.digest([result, prior])
    raise AssertionError("unreachable stage")
