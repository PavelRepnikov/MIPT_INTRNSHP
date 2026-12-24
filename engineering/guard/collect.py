"""Run irreversible stages with the existing isolated evaluator and sealed journals."""

import json
from contextlib import closing, nullcontext
from pathlib import Path

from benchmarks import deepseek
from collection import pool
from evaluator import sandbox
from experiments import records
from recovery import collect as prior
from recovery import panels
from recovery import protocol as previous
from recovery.subsets.run import Experiment
from search import logs, program
from study import register, searches, workflow
from study.ledger import Journal

from . import branch, common, planning, requests, survey
from . import protocol as d
from .scoring import GAP, require


def fixture(job, request):
    """Smoke test only. Use archived code and exercise two common rejected cases."""
    require(job.demo, "fixture boundary")
    index = request["round"]
    if index in (1, 2):
        data = common.fixed.source_path("subset" if index == 1 else "parent").read_bytes()
    else:
        data = (common.PROJECT / "quartet/videos/fresh.py.txt").read_bytes()
    definition = branch.definition(program.validate(program.definitions(data).decode())).decode()
    return {
        "model": "fixture",
        "source": definition if index != 3 else definition[:20],
        "input_tokens": 0,
        "output_tokens": 0,
        "seconds": 0,
        "finish_reason": "length" if index == 3 else "stop",
    }


def validate(parent, generation):
    """Validate both twins as one opportunity. Unchanged, invalid and lost slots stay empty."""
    if generation is None:
        return "interrupted", "No durable reply", None, None
    if generation["finish_reason"] != "stop":
        return "invalid", "Finish reason " + str(generation["finish_reason"]), None, None
    try:
        edited = branch.proposal(parent, generation["source"])
        guarded = branch.restrict(parent, edited)
    except ValueError as exc:
        status = "unchanged" if str(exc).endswith("Changed phases: none.") else "invalid"
        return status, str(exc)[:180], None, None
    return "accepted", "", edited.source, guarded


def outcomes(trials):
    return [t["feedback"]["outcome"] for t in trials]


def observed(values, policy):
    if not policy:
        return ["unavailable"] * 8
    if len(values) == 8:
        return values
    return values + [GAP] + ["unavailable"] * (7 - len(values))


class Search(prior.Collector):
    def evaluate(self, slot, name, raw):
        folder = self.journal.path / prior.key(slot, name)
        if raw is None:
            return []
        self.journal.program(folder / "program.py", raw)
        job = self.job(slot, name, self.design["panels"][slot - 1])
        return self.trial_batch(job, raw)

    def parents(self):
        programs = d.parents(self.plan["demo"])
        candidates = []
        scores = []
        for i, slot in enumerate(self.design["order"], 1):
            raw = programs[slot]
            nominated = self.plan["nominees"][slot - 1]
            trials = self.evaluate(slot, "parent", raw) if nominated in self.readings else []
            status = requests.eligibility(trials, raw, self.readings, nominated)
            info = {
                "slot": slot,
                "name": "parent",
                "policy": sandbox.identifier(raw) if nominated in self.readings else None,
                "nominated": nominated,
                "status": status,
                "outcomes": outcomes(trials),
            }
            self.journal.fixed(
                self.journal.path / prior.key(slot, "parent") / "decision.json",
                {**info, "trials": trials},
            )
            scores.append(info)
            self.status[status] += 1
            if status == "eligible":
                candidates.append(slot)
            if i % 10 == 0 and not self.journal.readonly:
                print("Screened", i, "of", len(programs), flush=True)
        picked = planning.admission(programs, candidates)
        prompts = {}
        for slot in picked:
            row = logs.read(self.journal.path / prior.key(slot, "parent") / "decision.json")
            bodies = requests.bodies(row["trials"], programs[slot], self.readings)
            prompts[str(slot)] = {arm: logs.digest(body) for arm, body in bodies.items()}
        return {
            "screen": scores,
            "positions": 8 * len(programs),
            "eligible": candidates,
            "selected": picked,
            "schedule": planning.pairs(picked),
            "prompts": prompts,
            "budget": planning.budget(len(picked), demo=self.plan["demo"]),
        }

    def request(self, slot, index, arm, body, parent):
        name = f"{arm}{index}"
        job = self.job(slot, name, self.design["panels"][slot - 1])
        folder = self.journal.path / job.key
        request = {
            "slot": slot,
            "round": index,
            "arm": arm,
            "body": body,
            "parent": sandbox.identifier(parent),
        }
        size = len(json.dumps(body).encode())
        token = logs.digest(request)
        self.journal.fixed(folder / "request.json", request)
        provider = fixture if job.demo else searches.live_reply
        origin, generation = searches._reply(
            self.journal, job, folder, request, token, size, None, provider
        )
        status, reason, plain, wrapped = validate(parent, generation)
        self.status[status] += 1
        self.tally.update(slots=1)
        if origin == "live":
            self.tally.update(calls=1, request_bytes=size)
        usage = None
        if generation is None:
            self.tally["unknown"] += 1
        else:
            usage = {k: generation[k] for k in ("input_tokens", "output_tokens", "seconds")}
            self.tally.update(usage)
        info = {
            "round": index,
            "arm": arm,
            "origin": origin,
            "bytes": size,
            "request": token,
            "usage": usage,
            "status": status,
            "reason": reason,
            "plain": sandbox.identifier(plain) if plain else None,
            "guarded": sandbox.identifier(wrapped) if wrapped else None,
        }
        return info, plain, wrapped

    def repairs(self):
        enrollment = self.history["parents"]
        selected = enrollment["selected"]
        require(selected, "no parents eligible for revision")
        originals = {s: self.parent(s) for s in selected}
        bodies = {
            s: requests.bodies(row["trials"], parent, self.readings)
            for s, (row, parent) in originals.items()
        }
        trials = {slot: {} for slot in selected}
        calls = []
        for pair in enrollment["schedule"]:
            slot, index = pair["slot"], pair["round"]
            original, parent = originals[slot]
            for arm in pair["order"]:
                body = bodies[slot][arm]
                require(logs.digest(body) == enrollment["prompts"][str(slot)][arm], "frozen prompt")
                info, plain, guarded = self.request(slot, index, arm, body, parent)
                calls.append({"slot": slot, **info})
                variants = (
                    [("focused", guarded)]
                    if arm == "focused"
                    else [("open", plain), ("wrapped", guarded)]
                )
                for rule, source in variants:
                    name = f"{rule}{index}"
                    observed_trials = self.evaluate(slot, name, source)
                    summary = {
                        "slot": slot,
                        "name": name,
                        "policy": sandbox.identifier(source) if source else None,
                        "outcomes": outcomes(observed_trials),
                    }
                    summary["gate"] = planning.gate(original["outcomes"], summary["outcomes"])
                    trials[slot][name] = summary
                    self.journal.fixed(
                        self.journal.path / prior.key(slot, name) / "decision.json",
                        {**summary, "request": info["request"], "trials": observed_trials},
                    )
                if not self.journal.readonly and (len(calls) % 4 == 0 or len(calls) == self.stop):
                    print(
                        "Revision slots",
                        len(calls),
                        "of",
                        enrollment["budget"]["requests"],
                        flush=True,
                    )
                if self.stop == len(calls):
                    return None
        decisions = []
        assignments = {}
        for slot in selected:
            row = originals[slot][0]
            choices = planning.choose(row["outcomes"], trials[slot])
            assignments[slot] = planning.deploy(row["policy"], choices, trials[slot])
            decisions.append({"slot": slot, "choices": choices, "proposals": trials[slot]})
        require(
            self.tally["calls"] <= enrollment["budget"]["calls"]
            and len(calls) == enrollment["budget"]["requests"],
            "model budget",
        )
        return {
            "positions": enrollment["budget"]["diagnostics"],
            "decisions": decisions,
            "calls": calls,
            "assignments": planning.test_order(selected, assignments),
        }

    def run(self):
        available = [[s for s in scenes if s in self.readings] for scenes in self.design["panels"]]
        panels.copy_starts(self.root, self.journal, {"panels": available})
        result = self.parents() if self.stage == "parents" else self.repairs()
        if result is None:
            return None
        return {**result, "status": dict(self.status), "usage": dict(self.tally)}


def assess(root, journal, trials, identity, history, blocked):
    budget = history["parents"]["budget"]
    scenes = identity["plan"]["test"][: budget["layouts"]]
    assignments = history["repairs"]["assignments"]
    require(len(assignments) == budget["selected"] > 0 and scenes, "positive assessment")
    experiment = Experiment(journal, trials, None)
    experiment.excluded = blocked.union(r["layout"] for r in history["survey"]["measurements"])
    for i, group in enumerate(assignments, 1):
        slot = group["slot"]
        for item in group["programs"]:
            stage = "parents" if item["source"] == "parent" else "repairs"
            path = root / stage / prior.key(slot, item["source"]) / "program.py"
            raw = sandbox.load_source(path)
            require(sandbox.identifier(raw) == item["policy"], "deployment bytes")
            experiment.execute(slot, item["name"], raw, scenes)
        if not journal.readonly:
            print("Assessment blocks", i, "of", len(assignments), flush=True)
    require(
        len(experiment.layouts) == len(set(experiment.layouts.values())),
        "distinct assessment layouts",
    )
    require(
        len(assignments) * len(planning.LABELS) * len(scenes) == budget["assessment"]
        and trials.counts["episodes"] + trials.counts["lost_attempts"]
        == len(experiment.jobs) * len(scenes)
        <= budget["assessment"],
        "assessment budget",
    )
    return {
        "scenes": scenes,
        "layouts": [experiment.layouts.get(s) for s in scenes],
        "positions": budget["assessment"],
        "jobs": experiment.jobs,
    }


def stage_run(root, identity, name, binding, history, blocked, *, readonly, stop):
    journal = Journal(root / name, binding, readonly=readonly)
    timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
    with timer as clock:
        checkpoint = clock.checkpoint if clock else None
        if name == "survey":
            result = survey.survey(journal, identity, blocked, checkpoint)
        else:
            with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
                if name == "test":
                    result = assess(root, journal, trials, identity, history, blocked)
                else:
                    result = Search(root, identity, journal, trials, stop, history).run()
            if result is None:
                return None
            result["executions"] = dict(trials.counts)
            result["dispatch"] = prior.dispatch(
                root, name, history["survey"], result.get("scenes", [])
            )
            require(
                result["dispatch"].get("confirmed", 0) == trials.counts["episodes"]
                and trials.counts["episodes"] + trials.counts["lost_attempts"]
                <= result["positions"],
                "recorded executions",
            )
    result["timing"] = logs.read(journal.path / "timing.json")
    require(not result["timing"]["running"], "active clock")
    return {
        "study": identity["id"],
        "stage": name,
        "previous": binding,
        "seal": journal.finish(result),
        "data": result,
    }


def run(target, *, live=False, audit=False, demo_root=None, stop=None):
    """Prove the prefix and its publication order before opening the requested stage."""
    demo = demo_root is not None
    require(
        target in d.STAGES and live == (target == "repairs" and not demo and not audit),
        "explicit live flag",
    )
    require(
        stop is None or (demo and target == "repairs" and not audit and stop > 0), "rehearsal pause"
    )
    root = Path(demo_root) if demo else d.ROOT
    identity = d.identity(demo=demo, runtime=not audit)
    if demo:
        require(
            not root.resolve().is_relative_to(d.ROOT.resolve())
            and not root.resolve().is_relative_to(d.case.ROOT.resolve()),
            "rehearsal directory",
        )
        blocked = set()
    else:
        if not audit:
            require(not d.receipt(target).exists(), "published stage")
            if live:
                deepseek.token()
        previous_commit, extra = d.prior_case()
        blocked = common.previous_layouts().union(extra)
        identity = {**identity, "case_receipt": previous_commit}
    manifest = workflow._open(root, identity, target == "survey" and not audit)
    revision = manifest["revision"]
    if not demo:
        register.git("merge-base", "--is-ancestor", previous_commit, revision)
        register.git("merge-base", "--is-ancestor", revision, "HEAD")
        require(manifest["machine"] == logs.read(previous.LOCK)["hardware"], "machine")
    binding = logs.digest(manifest)
    prior_revision = revision
    history = {}
    with logs.locked(root):
        for name in d.STAGES:
            readonly = name != target or audit
            result = stage_run(
                root,
                identity,
                name,
                binding,
                history,
                blocked,
                readonly=readonly,
                stop=stop if name == target else None,
            )
            if result is None:
                return None
            path = (root / d.receipt(name).name) if demo else d.receipt(name)
            if not readonly and not path.exists():
                logs.write(path, result)
            require(logs.read(path) == result, "stage commitment")
            if not demo and readonly:
                next_revision = register.publication(path)
                register.git("merge-base", "--is-ancestor", prior_revision, next_revision + "^")
                prior_revision = next_revision
            binding = logs.digest([result, prior_revision])
            history[name] = result["data"]
            if name == target:
                return result
    raise AssertionError("Unreachable stage")
