"""A one-way experiment journal with per-attempt recovery and offline re-selection."""

import multiprocessing
import random
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack

from benchmarks import deepseek
from evaluator import sandbox
from experiments import records
from search import logs, model
from study import register

from . import design as d
from . import experiment, ideas, measure, stats
from .policy import require


def dependencies(stage, *, history=True, runtime=False):
    lock = d.verify(history=history, runtime=runtime)
    previous = logs.digest(lock)
    receipts = {}
    last = d.LOCK
    for name in d.STAGES[: d.STAGES.index(stage)]:
        path = d.RECEIPTS[name]
        receipt = logs.read(path)
        require(receipt["previous"] == previous and receipt["stage"] == name, "stage order")
        if history:
            register.git(
                "merge-base",
                "--is-ancestor",
                register.publication(last),
                register.publication(path) + "^",
            )
        previous = logs.digest(receipt)
        last = path
        receipts[name] = receipt
    return lock, previous, receipts


def request_once(path, identity, live):
    """Persist the reservation first. A lost or failed call is never repeated."""
    if path.exists():
        record = logs.read(path)
        require(record["identity"] == identity, "model request")
        if "status" not in record:
            require(live, "unfinished request")
            logs.write(path, {**record, "status": "interrupted", "answer": None})
    else:
        require(live, "missing model request")
        path.parent.mkdir(parents=True, exist_ok=True)
        logs.write(path, {"identity": identity})
        try:
            answer = model.propose(identity["body"])
        except Exception as exc:  # noqa: BLE001 - mark the slot spent before aborting
            # Do not log exception messages, headers, raw provider responses or IDs.
            logs.write(
                path,
                {
                    "identity": identity,
                    "status": "failed",
                    "answer": None,
                    "error": type(exc).__name__,
                },
            )
            raise RuntimeError(f"Provider failure ({type(exc).__name__}), slot spent") from None
        logs.write(path, {"identity": identity, "status": "response", "answer": answer})
    record = logs.read(path)
    require(record["status"] in ("response", "failed", "interrupted"), "call outcome")
    answer = record["answer"]
    require((answer is not None) == (record["status"] == "response"), "reply presence")
    if answer is not None:
        require(
            set(answer)
            == {"model", "finish_reason", "source", "input_tokens", "output_tokens", "seconds"}
            and type(answer["source"]) is str
            and type(answer["model"]) is str
            and 0 <= answer["output_tokens"] <= ideas.TOKEN_CAP
            and answer["input_tokens"] > 0
            and answer["seconds"] >= 0,
            "response schema",
        )
    return record


class Ledger:
    def __init__(
        self, root, stage, plan, previous, *, history_layouts=(), pool=None, timer=None, live=False
    ):
        self.folder = root / stage
        self.stage = stage
        self.panels = d.panels(plan, stage)
        self.order_seed = plan["order_seed"]
        self.previous = previous
        self.head = previous
        self.pool = pool
        self.timer = timer
        self.live = live
        self.used = set(history_layouts)
        self.resets, self.layouts, self.cache, self.calls = {}, {}, {}, {}
        self.assignments = 0
        self.episodes_s = 0
        self.rounded, self.interruptions = 0, 0
        self.simulator = None
        self.batches = 0

    def ask(self, tag, body):
        require(
            tag not in self.calls
            and len(self.calls) < d.CALLS[self.stage]
            and body["model"] == model.MODEL
            and body["max_tokens"] == ideas.TOKEN_CAP,
            "model budget",
        )
        item = {"stage": self.stage, "previous": self.previous, "tag": tag, "body": body}
        record = request_once(self.folder / "calls" / f"{tag}.json", item, self.live)
        self.head = logs.digest([self.head, logs.digest(record)])
        reply = record["answer"]
        self.calls[tag] = {
            "digest": logs.digest(record),
            "status": record["status"],
            "parsed": ideas.decode(reply)[1],
            **({} if reply is None else {k: v for k, v in reply.items() if k != "source"}),
        }
        if self.timer:
            self.timer.checkpoint()
            print(
                f"{self.stage} · {len(self.calls)}/{d.CALLS[self.stage]} model slots · {self.calls[tag]['parsed']}",
                flush=True,
            )
        return reply

    def _read(self, panel, scene, policy):
        filename = measure.path(self.folder, scene, policy)
        if filename in self.cache:
            return self.cache[filename]
        packet = logs.read(filename)
        if scene not in self.resets:
            self.resets[scene] = measure.reset(self.folder, scene)
        expected = measure.binding(self.previous, self.stage, panel, scene, policy)
        result = measure.check(packet, expected, self.resets[scene])
        r = packet["result"]
        ep = r["episode"]
        if self.simulator is None:
            self.simulator = r["simulator"]
        require(self.simulator == r["simulator"], "simulator")
        layout = ep["layout_hash"]
        if str(scene) not in self.layouts:
            require(layout and layout not in self.used, "new physical layout")
            self.used.add(layout)
            self.layouts[str(scene)] = layout
        require(layout == self.layouts[str(scene)], "same layout")
        self.interruptions += packet["interruptions"]
        self.episodes_s += ep["elapsed_s"]
        self.rounded += int(r["capture"]["rounded_channels"] > 0)
        self.head = logs.digest([self.head, logs.digest(packet)])
        self.cache[filename] = result
        return result

    def _dispatch(self, panel, scenes, sources):
        jobs = []
        for scene in scenes:
            pending = []
            for policy, source in sources.items():
                filename = measure.path(self.folder, scene, policy)
                if filename in self.cache:
                    continue
                if filename.exists() and "result" in logs.read(filename):
                    continue
                pending.append(source)
            if pending:
                random.Random(f"{self.order_seed}/{self.stage}/{self.batches}/{scene}").shuffle(
                    pending
                )
                jobs.append(
                    self.pool.submit(
                        measure.execute,
                        self.folder,
                        self.previous,
                        self.stage,
                        panel,
                        scene,
                        pending,
                    )
                )
        done = 0
        for i, job in enumerate(as_completed(jobs), 1):
            done += job.result()
            if i % 4 == 0 or i == len(jobs):
                self.timer.checkpoint()
            if len(jobs) > 64 and (i % 16 == 0 or i == len(jobs)):
                print(
                    f"{self.stage} · {panel} batch {self.batches} · {i}/{len(jobs)} layouts",
                    flush=True,
                )
        if jobs:
            print(
                f"{self.stage} · {panel} batch {self.batches} · {done} new · {len(self.cache) + done} executions",
                flush=True,
            )

    def batch(self, panel, scenes, programs):
        require(
            scenes
            and len(set(scenes)) == len(scenes)
            and all(self.panels[s] == panel for s in scenes),
            "panel membership",
        )
        ids = {k: sandbox.identifier(source) for k, source in programs.items()}
        self.batches += 1
        self.head = logs.digest([self.head, panel, scenes, list(ids.items())])
        if self.pool:
            self._dispatch(panel, scenes, {ids[k]: source for k, source in programs.items()})
        self.assignments += len(scenes) * len(programs)
        return {k: [self._read(panel, s, p) for s in scenes] for k, p in ids.items()}

    def finish(self, data):
        require(set(self.cache) == set((self.folder / "raw").rglob("*.json")), "all trials used")
        require(set(self.resets) == set(self.panels), "all starts")
        require(
            {f"{s}.bin" for s in self.resets}
            == {p.name for p in (self.folder / "starts").glob("*.bin")},
            "start count",
        )
        require(
            len(self.calls) == d.CALLS[self.stage]
            and {f"{t}.json" for t in self.calls}
            == {p.name for p in (self.folder / "calls").glob("*.json")},
            "call count",
        )
        timing = logs.read(self.folder / "timing.json")
        require(not timing["running"] and timing["active_s"] >= 0, "timer")
        return {
            "stage": self.stage,
            "previous": self.previous,
            "head": self.head,
            "calls": self.calls,
            "assignments": self.assignments,
            "executions": len(self.cache),
            "commands": sum(r["steps"] for r in self.cache.values()),
            "errors": sum(r["error"] for r in self.cache.values()),
            "interruptions": self.interruptions,
            "rounded_resets": self.rounded,
            "worker_episode_seconds": round(self.episodes_s, 6),
            "timing": timing,
            "layouts": self.layouts,
            "data": data,
        }


def reconstruct(root, stage, inputs, **kwargs):
    lock, previous, receipts = inputs
    plan = lock["plan"]
    used = d.blocked()[1]
    for prior in receipts.values():
        used.update(prior["layouts"].values())
    ledger = Ledger(root, stage, plan, previous, history_layouts=used, **kwargs)
    data = experiment.run(stage, plan, {k: r["data"] for k, r in receipts.items()}, ledger)
    if stage == "assessment":
        data["contrasts"] = stats.assess(plan, data)
    return ledger, data


def verify_stage(root, stage, history=True):
    inputs = dependencies(stage, history=history)
    ledger, data = reconstruct(root, stage, inputs)
    result = ledger.finish(data)
    path = d.RECEIPTS[stage]
    require(logs.read(path) == result, "offline reconstruction")
    if history:
        last = d.STAGES.index(stage)
        prior = d.RECEIPTS[d.STAGES[last - 1]] if last else d.LOCK
        register.git(
            "merge-base",
            "--is-ancestor",
            register.publication(prior),
            register.publication(path) + "^",
        )
    return result


def collect(stage, workers, live=False):
    path = d.RECEIPTS[stage]
    require(
        not path.exists() and live == bool(d.CALLS[stage]), "new stage and explicit live access"
    )
    inputs = dependencies(stage, runtime=True)
    require(1 <= workers <= inputs[0]["max_workers"], "worker limit")
    if live:
        deepseek.token()
    folder = d.ROOT / stage
    folder.mkdir(parents=True, exist_ok=True)
    with logs.locked(d.ROOT):
        require(not path.exists(), "unsealed")
        with records.ActiveTimer(folder) as timer, ExitStack() as stack:
            pool = None
            if stage != "propose":
                pool = stack.enter_context(
                    ProcessPoolExecutor(
                        max_workers=workers,
                        mp_context=multiprocessing.get_context("spawn"),
                        initializer=measure.initialize,
                    )
                )
            ledger, data = reconstruct(d.ROOT, stage, inputs, pool=pool, timer=timer, live=live)
        result = ledger.finish(data)
        # Re-read every raw packet before sealing. Neither this nor audit can issue a request.
        require(inputs == dependencies(stage, runtime=True), "unchanged inputs")
        again, replayed = reconstruct(d.ROOT, stage, inputs)
        require(result == again.finish(replayed), "replay before sealing")
        logs.write(path, result)
        print(f"{stage} sealed · {result['executions']} executions · {result['commands']} commands")
