"""Resumable, one-shot revisions with paired public inputs and Git-committed boundaries."""

import json
from collections import Counter
from contextlib import closing, nullcontext
from pathlib import Path
from types import SimpleNamespace

from benchmarks import deepseek
from collection import pool
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs, program
from study import design, register, searches, workflow
from study.ledger import Journal
from study.rollouts import LOST

from . import feedback, panels
from . import protocol as p
from .protocol import require


def key(slot, arm):
    return f"{sim.PEG}/{slot:04}/{arm}"


def _fixture(job, request):
    """Fixed archived bytes exercise only the rehearsal. They never enter live prompts."""
    require(job.demo, "fixture boundary")
    slot, arm = request["slot"], request["arm"]
    name = None
    if arm == "parent":
        name = "wrist" if slot == 1 else ("fresh" if slot == 2 else None)
    elif arm == "masked":
        name = "wrist"  # unchanged
    elif arm == "context":
        name = "fresh"
    text = ""
    if name:
        source = (p.PROJECT / "quartet/videos" / (name + ".py.txt")).read_bytes()
        text = program.definitions(source).decode()
    return {
        "model": "fixture",
        "source": text,
        "input_tokens": 0,
        "output_tokens": 0,
        "seconds": 0,
        "finish_reason": "stop" if name else "length",
    }


def validate(generation, anchor, seen):
    if generation is None:
        return "interrupted", None, "No durable reply"
    if generation["finish_reason"] != "stop":
        return "invalid", None, "Finish reason " + str(generation["finish_reason"])
    try:
        proposal = program.validate(generation["source"], anchor=anchor)
    except ValueError as exc:
        return "invalid", None, str(exc)[:180]
    if anchor is not None and not proposal.changed:
        return "unchanged", None, "Parent syntax retained"
    if seen is not None:
        if proposal.identity in seen:
            return "duplicate", None, "Repeated initial syntax"
        seen.add(proposal.identity)
    return "accepted", proposal, ""


class Collector:
    """A single coordinator feeds the existing journal and isolated eight-worker evaluator."""

    def __init__(self, root, identity, journal, trials, stop, history):
        self.root = root
        self.plan = identity["plan"]
        self.journal = journal
        self.trials = trials
        self.stop = stop
        self.history = history
        self.stage = journal.path.name
        self.tally = Counter()
        self.status = Counter()
        self.seen = set()
        self.tested = {}
        self.earlier = panels.prior_layouts() if not self.plan["demo"] else set()
        self.design = history["survey"]
        self.readings = {r["seed"]: r["available"] for r in self.design["measurements"]}
        if self.stage == "test":
            self.earlier.update(r["layout"] for r in self.design["measurements"])

    def source(self, stage, slot, arm, policy):
        if not policy:
            return None
        file = self.root / stage / key(slot, arm) / "program.py"
        source = sandbox.load_source(file)
        require(sandbox.identifier(source) == policy, "committed program")
        return source

    def job(self, slot, arm, scenes):
        return SimpleNamespace(
            key=key(slot, arm),
            task=sim.PEG,
            max_tokens=design.MAX_TOKENS,
            camera_clearance=True,
            placement_entry=True,
            scenes=tuple(scenes),
            demo=self.plan["demo"],
        )

    def trial_batch(self, job, source):
        """Return no privileged fields to request construction."""
        diagnostic = self.stage != "test"
        out = []
        self.trials.scenes = job.scenes
        for scene in job.scenes:
            if source is None:
                out.append({"seed": scene, "feedback": {"outcome": "unavailable"}})
                continue
            record = self.trials.one(
                self.journal.path / job.key, job, scene, source, search=diagnostic
            )
            if record is None:
                if diagnostic:
                    break
                out.append({"seed": scene, "feedback": {"outcome": "interrupted"}})
                continue
            if diagnostic:
                out.append(evaluation.summarize(record))
            else:
                episode = record["episode"]
                layout = episode["layout_hash"]
                require(
                    layout not in self.earlier and self.tested.setdefault(scene, layout) == layout,
                    "held-out layout",
                )
                out.append({"seed": scene, "feedback": {"outcome": episode["outcome"]}})
        return out

    def proposal(self, slot, arm, body, scenes, anchor=None):
        job = self.job(slot, arm, scenes)
        path = self.journal.path / job.key
        request = {
            "slot": slot,
            "arm": arm,
            "body": body,
            "parent": None if anchor is None else sandbox.identifier(anchor),
        }
        size = len(json.dumps(body).encode())
        token = logs.digest(request)
        self.journal.fixed(path / "request.json", request)
        provider = _fixture if job.demo else searches.live_reply
        origin, generation = searches._reply(
            self.journal, job, path, request, token, size, None, provider
        )
        status, proposal, message = validate(
            generation, anchor, self.seen if anchor is None else None
        )
        row = {
            "slot": slot,
            "arm": arm,
            "request": token,
            "body": logs.digest(body),
            "origin": origin,
            "bytes": size,
            "status": status,
            "reason": message,
            "policy": None,
            "syntax": None,
            "changed": [],
            "trials": [],
            "usage": None,
        }
        self.tally.update(slots=1, positions=8)
        if origin == "live":
            self.tally.update(calls=1, request_bytes=size)
        if generation is None:
            self.tally["unknown"] += 1
        else:
            row["usage"] = {k: generation[k] for k in ("input_tokens", "output_tokens", "seconds")}
            self.tally.update(row["usage"])
        if proposal:
            source = proposal.source
            self.journal.program(path / "program.py", source)
            trials = self.trial_batch(job, source)
            row.update(
                policy=sandbox.identifier(source),
                syntax=proposal.identity,
                changed=proposal.changed,
                trials=trials,
            )
            if len(trials) != 8:
                row["status"] = "incomplete"
        self.status[row["status"]] += 1
        self.journal.fixed(path / "decision.json", row)
        return row

    def orders(self, slot):
        panel = self.design["assignments"][slot - 1]
        return self.design["panels"][panel]

    def parent(self, slot):
        path = self.root / "parents" / key(slot, "parent")
        row = logs.read(path / "decision.json")
        source = self.source("parents", slot, "parent", row["policy"])
        return row, source

    def pause(self):
        if not self.journal.readonly and (
            self.tally["slots"] % 12 == 0 or self.stop == self.tally["slots"]
        ):
            print(self.stage, "charged proposal slots", self.tally["slots"], flush=True)
        return self.stop == self.tally["slots"]

    def parents(self):
        eligible = {}
        for slot, idea in enumerate(self.plan["instructions"], 1):
            row = self.proposal(slot, "parent", feedback.initial(idea), self.orders(slot))
            source = self.source("parents", slot, "parent", row["policy"])
            if feedback.eligible(row["trials"], source):
                eligible[slot] = row
            if self.pause():
                return None
        priority = [i for i in self.plan["priority"] if i in eligible]
        chosen = priority[: self.plan["max_parents"]]
        pairs = []
        for i, slot in enumerate(chosen):
            row, source = self.parent(slot)
            require(row == eligible[slot], "selected parent")
            trials = row["trials"]
            requests = feedback.requests(trials, source, self.readings)
            errors = [t for t in trials if t["feedback"]["outcome"] == "policy_error"]
            clean = [t for t in trials if t["feedback"]["outcome"] not in evaluation.ERRORS]
            pairs.append(
                {
                    "slot": slot,
                    "panel": self.design["assignments"][slot - 1],
                    "idea": self.plan["instructions"][slot - 1],
                    "policy": row["policy"],
                    "syntax": row["syntax"],
                    "order": self.plan["prompt_order"][i],
                    "test_order": self.plan["test_order"][i],
                    "exceptions": len(errors),
                    "partial": bool(clean),
                    "missing_target": any(not self.readings[t["seed"]]["target"] for t in errors)
                    and any(self.readings[t["seed"]]["target"] for t in clean),
                    "prompts": {arm: logs.digest(body) for arm, body in requests.items()},
                }
            )
        return {"eligible": priority, "pairs": pairs, "budget": p.budget(self.plan, len(pairs))}

    def repairs(self):
        results = []
        for pair in self.history["parents"]["pairs"]:
            slot = pair["slot"]
            row, source = self.parent(slot)
            require(row["policy"] == pair["policy"], "anchor")
            before = outcomes(row)
            result = {"slot": slot, "parent": row["policy"], "arms": {}}
            requests = feedback.requests(row["trials"], source, self.readings)
            for arm in pair["order"]:
                body = requests[arm]
                require(logs.digest(body) == pair["prompts"][arm], "fixed revision request")
                edit = self.proposal(slot, arm, body, self.orders(slot), source)
                decision = feedback.gate(before, outcomes(edit))
                result["arms"][arm] = {
                    "policy": edit["policy"],
                    "status": edit["status"],
                    "gate": decision,
                    "deploy": arm if decision == "adopt" else "parent",
                }
                if self.pause():
                    return None
            results.append(result)
        return {"decisions": results}

    def test(self):
        decisions = self.history["repairs"]["decisions"]
        selected = self.history["parents"]
        scenes = self.plan["test"][: selected["budget"]["held_out"]]
        for i, (pair, result) in enumerate(zip(selected["pairs"], decisions, strict=True), 1):
            slot = pair["slot"]
            require((result["slot"], result["parent"]) == (slot, pair["policy"]), "parent order")
            for arm in pair["test_order"]:
                parent = arm == "parent"
                policy = result["parent"] if parent else result["arms"][arm]["policy"]
                source = self.source("parents" if parent else "repairs", slot, arm, policy)
                job = self.job(slot, arm, scenes)
                trials = self.trial_batch(job, source)
                self.tally["positions"] += len(scenes)
                self.journal.fixed(
                    self.journal.path / job.key / "panel.json",
                    {
                        "slot": slot,
                        "arm": arm,
                        "policy": policy,
                        "outcomes": [t["feedback"]["outcome"] for t in trials],
                    },
                )
            if not self.journal.readonly:
                print("Assessment blocks", i, "of", len(decisions), flush=True)
        require(len(self.tested) == len(set(self.tested.values())), "distinct held-out layouts")
        return {"scenes": scenes, "layouts": [self.tested.get(s) for s in scenes]}

    def run(self):
        if self.stage != "test":
            panels.copy_starts(self.root, self.journal, self.design)
        data = getattr(self, self.stage)()
        if data is None:
            return None
        return {
            **data,
            "usage": dict(self.tally),
            "status": dict(self.status),
            "executions": dict(self.trials.counts),
        }


def outcomes(row):
    return [t["feedback"]["outcome"] for t in row["trials"]]


def dispatch(root, stage, design, test_seeds):
    """Match every reserved scene to the serial journal or a documented interruption."""
    canonical = root / stage
    side = root / "dispatch" / stage
    require(logs.read(side / "implementation.json") == pool.implementation(), "pool implementation")
    totals = Counter()
    seen = set()
    for path in sorted(side.glob("*/*/*/batch-*/intent.json")):
        folder = path.parent
        target = folder.parent.relative_to(side)
        slot = int(target.parts[1])
        seq = test_seeds if stage == "test" else design["panels"][design["assignments"][slot - 1]]
        offset = int(folder.name.removeprefix("batch-"))
        file = "panel.json" if stage == "test" else "decision.json"
        policy = logs.read(canonical / target / file)["policy"]
        intent = logs.read(path)
        batch = intent["batch"]
        scenes = seq[offset : offset + pool.WIDTH]
        require(
            scenes
            and offset % pool.WIDTH == 0
            and batch
            == {
                "path": str(target),
                "key": str(target),
                "stage": stage,
                "search": stage != "test",
                "policy": policy,
                "scenes": scenes,
            },
            "batch identity",
        )
        totals["batches"] += 1
        complete = folder / "complete.json"
        if complete.exists():
            receipt = logs.read(complete)
            require(
                receipt["batch"] == logs.digest(intent)
                and receipt["results"].keys() == set(map(str, scenes[int(intent["skip_first"]) :])),
                "completed batch",
            )
            totals["complete"] += 1
            totals["seconds"] += receipt["seconds"]
        else:
            totals["partial"] += 1
        interrupted = False
        for scene in scenes:
            row = pool.staged(folder, batch, scene)
            file = canonical / target / f"{scene}.json"
            require(file not in seen, "unique dispatch")
            seen.add(file)
            if interrupted:
                require(not file.exists(), "diagnostic stopped after gap")
                totals["discarded" if row != LOST else "missing"] += 1
            else:
                require(logs.read(file) == row, "bound worker output")
                totals["confirmed" if row != LOST else "lost"] += 1
                interrupted = row == LOST and stage != "test"
    for f in canonical.glob("*/*/*/*.json"):
        if f.stem.isdigit() and f not in seen:
            require(logs.read(f) == LOST, "undispatched execution")
            totals["lost_before_dispatch"] += 1
    return dict(totals)


def stage_run(root, identity, name, binding, history, *, readonly, stop):
    journal = Journal(root / name, binding, readonly=readonly)
    timer = nullcontext() if journal.readonly else records.ActiveTimer(journal.path)
    with timer as clock:
        checkpoint = clock.checkpoint if clock else None
        if name == "survey":
            result = panels.survey(journal, identity, checkpoint)
        else:
            with closing(pool.SceneTrials(journal, identity["simulators"], checkpoint)) as trials:
                result = Collector(root, identity, journal, trials, stop, history).run()
            if result is None:
                return None
            result["dispatch"] = dispatch(root, name, history["survey"], result.get("scenes", []))
            require(
                result["dispatch"].get("confirmed", 0) == result["executions"].get("episodes", 0),
                "executed scene coverage",
            )
    result["timing"] = logs.read(journal.path / "timing.json")
    require(not result["timing"]["running"], "active timer")
    seal = journal.finish(result)
    return {
        "study": identity["id"],
        "stage": name,
        "previous": binding,
        "seal": seal,
        "data": result,
    }


def run(target, *, live=False, audit=False, demo_root=None, stop=None):
    """Reconstruct the full prefix before allowing any operation in a later stage."""
    demo = demo_root is not None
    require(
        target in p.STAGES
        and live == (target in ("parents", "repairs") and not demo and not audit),
        "paid access flag",
    )
    require(
        stop is None or (demo and target in ("parents", "repairs") and not audit and stop > 0),
        "rehearsal pause",
    )
    root = Path(demo_root) if demo else p.ROOT
    if demo:
        require(not root.resolve().is_relative_to(p.ROOT.resolve()), "rehearsal directory")
    identity = p.identity(demo=demo, runtime=not audit)
    if not demo and not audit:
        require(not p.receipt(target).exists(), "stage already published, use audit")
        if live:
            deepseek.token()
    manifest = workflow._open(root, identity, target == "survey" and not audit)
    if not demo:
        register.git("merge-base", "--is-ancestor", identity["commit"], manifest["revision"])
        register.git("merge-base", "--is-ancestor", manifest["revision"], "HEAD")
        require(manifest["machine"] == logs.read(p.LOCK)["hardware"], "collection machine")
    binding = logs.digest(manifest)
    prior = manifest["revision"]
    history = {}
    with logs.locked(root):
        for name in p.STAGES:
            readonly = name != target or audit
            result = stage_run(
                root,
                identity,
                name,
                binding,
                history,
                readonly=readonly,
                stop=stop if name == target else None,
            )
            if result is None:
                return None
            file = root / (p.RECEIPTS[name] + ".json") if demo else p.receipt(name)
            if not readonly and not file.exists():
                logs.write(file, result)
            require(logs.read(file) == result, "stage commitment")
            if not demo and readonly:
                next_revision = register.publication(file)
                register.git("merge-base", "--is-ancestor", prior, next_revision + "^")
                prior = next_revision
            binding = logs.digest([result, prior])
            history[name] = result["data"]
            if name == target:
                return result
    raise AssertionError("Unreachable stage")
