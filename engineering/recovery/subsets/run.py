"""Collect isolated executions. Bind all choices before evaluating the new start panel."""

import random
from collections import Counter
from contextlib import closing, nullcontext
from types import SimpleNamespace

from collection import pool
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, program
from study import register, workflow
from study.ledger import Journal

from .. import collect, panels
from .. import protocol as p
from ..protocol import require
from . import design as d


def original(slot, arm):
    stage = "parents" if arm == "parent" else "repairs"
    folder = p.ROOT / stage / collect.key(slot, arm)
    row = logs.read(folder / "decision.json")
    require((slot, arm) == (row["slot"], row["arm"]), "original address")
    if row["policy"] is None:
        require(arm != "parent" and not row["trials"], "unavailable revision")
        return row, None
    data = sandbox.load_source(folder / "program.py")
    source = program.validate(program.definitions(data).decode())
    require(
        source.source == data
        and row["policy"] == sandbox.identifier(data)
        and source.identity == row["syntax"]
        and len(row["trials"]) == 8,
        "original candidate",
    )
    return row, source


def assemble(parent, after, k):
    try:
        candidate = d.splice(parent, after, k)
    except d.InvalidAssembly as exc:
        return None, str(exc)[:180]
    return candidate.source, ""


def screen_one(pair, previous, submit):
    """The submit hook gets bytes and an address. It only returns eight outcomes or a gap."""
    slot = pair["slot"]
    before, parent = original(slot, "parent")
    require(before["policy"] == pair["policy"] == previous["parent"], "parent identity")
    location = d.site(parent, before["trials"])
    result = {"slot": slot, "parent": before["policy"], "site": location, "arms": {}}
    for arm in pair["order"]:
        row, child = original(slot, arm)
        prior = previous["arms"][arm]
        require(prior["policy"] == row["policy"], "revision identity")
        full = d.mask(parent, child) if child else 0
        require(full == sum(d.BITS[k] for k in row["changed"]), "phase changes")
        outcomes = {0: collect.outcomes(before)}
        policies = {}
        if child:
            require(full > 0, "nonempty full change")
            outcomes[full] = collect.outcomes(row)
            policies[str(full)] = row["policy"]
            for k in d.masks(full):
                data, reason = assemble(parent, child, k)
                policies[str(k)] = sandbox.identifier(data) if data else None
                outcomes[k] = submit(slot, arm, k, data, reason)
        choice = d.decide(outcomes, full, location)
        require(
            choice["selected"]["full"] == (full if prior["gate"] == "adopt" else 0),
            "unchanged full deployment",
        )
        result["arms"][arm] = {"full": full, "policies": policies, **choice}
    return result


class Experiment:
    def __init__(self, journal, trials, survey):
        self.journal = journal
        self.trials = trials
        self.survey = survey
        self.jobs = []
        self.layouts = {}
        self.excluded = set()
        self.positions = 0

    def execute(self, slot, name, data, scenes, reason=""):
        diagnostic = self.journal.path.name == "screen"
        job = SimpleNamespace(
            task=sim.PEG,
            key=collect.key(slot, name),
            camera_clearance=True,
            placement_entry=True,
            scenes=tuple(scenes),
        )
        path = self.journal.path / job.key
        outcomes = []
        policy = sandbox.identifier(data) if data else None
        require(bool(data) != bool(reason), "source or reason")
        if data:
            self.journal.program(path / "program.py", data)
            self.trials.scenes = job.scenes
            for scene in scenes:
                rec = self.trials.one(path, job, scene, data, search=diagnostic)
                if rec is None:
                    if diagnostic:
                        break
                    outcomes.append("interrupted")
                    continue
                ep = rec["episode"]
                layout = ep["layout_hash"]
                require(
                    layout not in self.excluded
                    and self.layouts.setdefault(scene, layout) == layout,
                    "matched layout",
                )
                outcomes.append(ep["outcome"])
        info = {"slot": slot, "name": name, "policy": policy, "reason": reason}
        leaf = "decision.json" if diagnostic else "panel.json"
        self.journal.fixed(path / leaf, {**info, "outcomes": outcomes})
        self.jobs.append(info)
        return outcomes

    def diagnostic(self, slot, arm, k, data, reason):
        scenes = self.survey["panels"][self.survey["assignments"][slot - 1]]
        self.positions += len(scenes)
        return self.execute(slot, f"{arm}{k:02d}", data, scenes, reason)

    def report(self, i):
        if not self.journal.readonly:
            print(self.journal.path.name, "blocks", i, "of 48", flush=True)

    def screen(self):
        panels.copy_starts(p.ROOT, self.journal, self.survey)
        inputs = logs.read(p.receipt("parents"))["data"]["pairs"]
        originals = logs.read(p.receipt("repairs"))["data"]["decisions"]
        require(len(inputs) == 48, "parent set")
        rows = []
        for pair, previous in zip(inputs, originals, strict=True):
            rows.append(screen_one(pair, previous, self.diagnostic))
            self.report(len(rows))
        require(Counter(j["name"][:-2] for j in self.jobs) == d.TOTAL, "all proper subsets")
        require(self.positions == 8 * sum(d.TOTAL.values()), "diagnostic budget")
        return {"decisions": rows}

    def fresh(self, screen):
        # The previous assessment is used only for the collision check.
        self.excluded = panels.prior_layouts()
        self.excluded.update(r["layout"] for r in self.survey["measurements"])
        layouts = logs.read(p.receipt("test"))["data"]["layouts"]
        require(None not in layouts, "known previous physical layouts")
        self.excluded.update(layouts)
        rng = random.Random(d.ORDER)
        scenes = d.scenes()
        assignments = []
        for pair in screen["decisions"]:
            slot = pair["slot"]
            entries, order = d.order(pair, rng)
            files = {pair["parent"]: p.ROOT / "parents" / collect.key(slot, "parent")}
            for arm in p.ARMS:
                row = pair["arms"][arm]
                for k, policy in row["policies"].items():
                    if policy is None:
                        continue
                    if int(k) == row["full"]:
                        folder = p.ROOT / "repairs" / collect.key(slot, arm)
                    else:
                        folder = (
                            self.journal.path.parent
                            / "screen"
                            / collect.key(slot, f"{arm}{int(k):02d}")
                        )
                    files.setdefault(policy, folder)
            self.positions += len(scenes) * len(entries)
            for i, policy in enumerate(order):
                data = sandbox.load_source(files[policy] / "program.py")
                require(sandbox.identifier(data) == policy, "sealed selected source")
                self.execute(slot, f"policy{i:02d}", data, scenes)
            assignments.append({"slot": slot, "entries": entries, "order": order})
            self.report(len(assignments))
        require(len(self.layouts) == len(set(self.layouts.values())) == d.N, "fresh starts")
        require(self.positions == 48 * d.N * 13, "comparison budget")
        return {
            "scenes": scenes,
            "layouts": [self.layouts[s] for s in scenes],
            "assignments": assignments,
        }


def stage_run(name, binding, identity, survey, screen, *, audit):
    journal = Journal(d.ROOT / name, binding, readonly=audit)
    timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
    with timer as clock:
        checkpoint = clock.checkpoint if clock else None
        with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
            experiment = Experiment(journal, trials, survey)
            result = experiment.screen() if name == "screen" else experiment.fresh(screen)
        result["jobs"] = experiment.jobs
        result["positions"] = experiment.positions
        result["executions"] = dict(trials.counts)
        result["dispatch"] = collect.dispatch(d.ROOT, name, survey, result.get("scenes", []))
        require(
            result["dispatch"].get("confirmed", 0) == trials.counts["episodes"],
            "executed scene coverage",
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
    identity = d.identity(runtime=not audit)
    if not audit:
        require(not d.RECEIPTS[d.STAGES.index(target)].exists(), "stage already published")
    # Verify original diagnostics from the original paid records. No model access.
    collect.run("repairs", audit=True)
    survey = logs.read(p.receipt("survey"))["data"]
    manifest = workflow._open(d.ROOT, identity, target == "screen" and not audit)
    require(manifest["machine"] == logs.read(p.LOCK)["hardware"], "machine")
    prior = manifest["revision"]
    register.git("merge-base", "--is-ancestor", identity["commit"], prior)
    register.git("merge-base", "--is-ancestor", prior, "HEAD")
    binding = logs.digest(manifest)
    screen = None
    with logs.locked(d.ROOT):
        for name, file in zip(d.STAGES, d.RECEIPTS, strict=True):
            readonly = audit or name != target
            result = stage_run(name, binding, identity, survey, screen, audit=readonly)
            if not readonly and not file.exists():
                logs.write(file, result)
            require(logs.read(file) == result, "phase experiment receipt")
            if readonly:
                next_revision = register.publication(file)
                register.git("merge-base", "--is-ancestor", prior, next_revision + "^")
                prior = next_revision
            if name == target:
                return result
            screen = result["data"]
            binding = logs.digest([result, prior])
    raise AssertionError("unreachable stage")
