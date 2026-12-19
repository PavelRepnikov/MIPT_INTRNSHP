"""Resumable simulator collection and deterministic, read-only reconstruction."""

import hashlib
import multiprocessing as mp
import random
from concurrent.futures import ProcessPoolExecutor

from evaluator import simulator as sim
from experiments import records
from search import logs
from study import register

from . import design as d
from . import engine, scoring

_env = None
_root = None
_lock = None
_stage = None
_previous = None


def key(pid, scene, move):
    return f"{pid:02d}/{scene:010d}/{move}.json"


def raw(root, stage, pid, scene, move):
    return root / stage / "raw" / key(pid, scene, move)


def binding(stage, pid, scene, move, previous):
    return {"stage": stage, "parent": pid, "scene": scene, "move": move, "previous": previous}


def load(path, expected):
    packet = logs.read(path)
    d.require(packet["binding"] == expected and "result" in packet, "completed bound run")
    return packet["result"]


def initialize(root, lock, stage, previous):
    global _env, _root, _lock, _stage, _previous
    _env = sim.make_env(sim.PEG, False)
    _root, _lock, _stage, _previous = root, lock, stage, previous


def execute(pid, scene, move, original=None):
    """Only infrastructure interruptions can leave an intent without a result."""
    path = raw(_root, _stage, pid, scene, move)
    request = binding(_stage, pid, scene, move, _previous)
    interruptions = 0
    if path.exists():
        saved = logs.read(path)
        d.require(saved["binding"] == request, "same scheduled run")
        if "result" in saved:
            return saved["result"]
        interruptions = saved["interruptions"] + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    intent = {"binding": request, "interruptions": interruptions}
    logs.write(path, intent)
    base = "screen" if _stage == "search" else _stage
    env = engine.Instrument(_env, _root / base, replay=move != scoring.BASE)
    if move == scoring.BASE:
        source = d.source(_lock["plan"]["parents"][pid - 1])
        result = engine.baseline(env, source, scene)
    else:
        result = engine.branch(env, original, move)
    logs.write(path, {**intent, "result": result})
    return result


def screen(pid):
    count = 0
    for scene in _lock["plan"]["screen"][str(pid)]:
        result = execute(pid, scene, scoring.BASE)
        count += int(scoring.eligible(result))
        if count == d.CASES:
            break
    return count


def search(job):
    pid, scene, move, base_binding = job
    original = load(raw(_root, "screen", pid, scene, scoring.BASE), base_binding)
    execute(pid, scene, move, original)


def assess(job):
    # One worker owns a scene, hence also the matched reset across programs.
    scene, parents, chosen = job
    rng = random.Random(d.ORDER_SEED + scene)
    rng.shuffle(parents)
    for pid in parents:
        original = execute(pid, scene, scoring.BASE)
        if original["end"] is not None:
            moves = [0, 1, chosen]
            rng.shuffle(moves)
            for move in moves:
                execute(pid, scene, move, original)


def jobs(stage, lock, receipts):
    if stage == "screen":
        return screen, list(range(1, d.GROUPS + 1))
    screen_result = receipts["screen"]["data"]
    if stage == "search":
        items = []
        for pid, scene in screen_result["cases"]:
            req = binding("screen", pid, scene, scoring.BASE, logs.digest(lock))
            items.extend((pid, scene, m, req) for m in (scoring.REPLAY, *scoring.ALTERNATIVES))
        random.Random(d.ORDER_SEED).shuffle(items)
        return search, items
    chosen = receipts["search"]["data"]["selected"]
    parents = screen_result["parents"] + screen_result["unseen"]
    return assess, [(s, list(parents), chosen) for s in lock["plan"]["assessment"]]


def dependencies(stage, history=True, runtime=False):
    lock = d.verify(history=history, runtime=runtime)
    previous = logs.digest(lock)
    receipts = {}
    last = d.LOCK
    for name in d.STAGES[: d.STAGES.index(stage)]:
        path = d.RECEIPTS[name]
        receipt = logs.read(path)
        d.require(receipt["previous"] == previous and receipt["stage"] == name, "stage order")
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


class Reader:
    """One pass over the exact scheduled evidence, including all screen failures."""

    def __init__(self, root, stage, lock, previous):
        self.root, self.stage, self.previous = root, stage, previous
        self.plan = lock["plan"]
        self.folder = root / stage
        self.paths, self.layouts, self.resets = set(), {}, {}
        self.rows = []
        self.head = previous
        self.interruptions = 0
        self.elapsed = 0
        self.simulator = None
        self.rounded = 0

    def read(self, pid, scene, move, original=None):
        path = raw(self.root, self.stage, pid, scene, move)
        d.require(path not in self.paths, "duplicate execution")
        self.paths.add(path)
        packet = logs.read(path)
        d.require(
            packet["binding"] == binding(self.stage, pid, scene, move, self.previous),
            "dispatch identity",
        )
        r = packet["result"]
        self.head = logs.digest([self.head, logs.digest(packet)])
        self.interruptions += packet["interruptions"]
        self.rounded += int(r["capture"]["rounded_channels"] > 0)
        self.elapsed += r["episode"]["elapsed_s"]
        if move == scoring.BASE:
            original = r
            if self.simulator is None:
                self.simulator = r["simulator"]
            d.require(r["simulator"] == self.simulator, "simulator metadata")
            ep = r["episode"]
            layout = ep["layout_hash"]
            d.require(self.layouts.setdefault(scene, layout) == layout, "scene layout")
            proof = [ep["state_hashes"][0], ep["reset_sensor_hash"]]
            if scene not in self.resets:
                binary = (self.folder / "starts" / f"{scene}.bin").read_bytes()
                token = logs.digest([self.simulator, layout, proof[0]])
                d.require(
                    hashlib.sha256(binary[32:]).digest() == binary[:32]
                    and binary[32:96] == token.encode("ascii")
                    and hashlib.sha256(binary[96:]).hexdigest() == proof[1],
                    "reset signature",
                )
            d.require(self.resets.setdefault(scene, proof) == proof, "matched initial state")
        self.rows.append(scoring.measure(self.plan["parents"][pid - 1], scene, move, r, original))
        return r

    def screening(self):
        cases, parents, screened = [], [], {}
        for pid in range(1, d.GROUPS + 2):
            offered = []
            for scene in self.plan["screen"][str(pid)]:
                r = self.read(pid, scene, scoring.BASE)
                if scoring.eligible(r):
                    offered.append([pid, scene])
                    if len(offered) == d.CASES:
                        break
            screened[str(pid)] = len(offered)
            if len(offered) == d.CASES:
                cases.extend(offered)
                parents.append(pid)
            if len(parents) == d.GROUPS:
                break
        d.require(len(parents) == d.GROUPS, "insufficient eligible controllers")
        return {
            "cases": cases,
            "parents": parents,
            "screened": screened,
            "unseen": list(range(d.GROUPS + 2, 2 * d.GROUPS + 2)),
        }

    def branches(self, cases, registration):
        for pid, scene in cases:
            expected = binding("screen", pid, scene, scoring.BASE, registration)
            original = load(raw(self.root, "screen", pid, scene, scoring.BASE), expected)
            d.require(scoring.eligible(original), "eligible time limit")
            for move in (scoring.REPLAY, *scoring.ALTERNATIVES):
                self.read(pid, scene, move, original)
        return scoring.search(self.rows)

    def transfer(self, training, chosen):
        for scene in self.plan["assessment"]:
            for pid in training["parents"] + training["unseen"]:
                base = self.read(pid, scene, scoring.BASE)
                if base["end"] is not None:
                    for move in (0, 1, chosen):
                        self.read(pid, scene, move, base)
        pairs = scoring.paired(self.rows, training["parents"], chosen)
        return scoring.assessment(pairs)

    def finish(self, prior):
        d.require(self.paths == set((self.folder / "raw").rglob("*.json")), "no extra executions")
        if self.layouts:
            used = d.blocked()[1].union(prior)
            d.require(
                len(self.layouts) == len(set(self.layouts.values()))
                and used.isdisjoint(self.layouts.values()),
                "new distinct physical layouts",
            )
            d.require(
                set((self.folder / "starts").glob("*.bin"))
                == {self.folder / "starts" / f"{s}.bin" for s in self.layouts},
                "reset coverage",
            )
        timing = logs.read(self.folder / "timing.json")
        d.require(not timing["running"], "collection completed")
        return {
            "stage": self.stage,
            "previous": self.previous,
            "head": self.head,
            "layouts": {str(k): v for k, v in self.layouts.items()},
            "executions": len(self.paths),
            "commands": sum(r["steps"] for r in self.rows),
            "interrupted": self.interruptions,
            "rounded_resets": self.rounded,
            "worker_episode_seconds": self.elapsed,
            "timing": timing,
        }


def reconstruct(root, stage, lock, previous, receipts):
    reader = Reader(root, stage, lock, previous)
    prior = set()
    if stage == "screen":
        data = reader.screening()
    else:
        training = receipts["screen"]["data"]
        if stage == "search":
            data = reader.branches(training["cases"], logs.digest(lock))
        else:
            prior.update(receipts["screen"]["layouts"].values())
            data = reader.transfer(training, receipts["search"]["data"]["selected"])
    return {**reader.finish(prior), "data": data}, reader.rows


def verify_stage(root, stage, history=True):
    lock, previous, receipts = dependencies(stage, history)
    receipt, rows = reconstruct(root, stage, lock, previous, receipts)
    path = d.RECEIPTS[stage]
    d.require(logs.read(path) == receipt, "recomputed receipt")
    if history:
        before = d.LOCK if not receipts else d.RECEIPTS[next(reversed(receipts))]
        register.git(
            "merge-base",
            "--is-ancestor",
            register.publication(before),
            register.publication(path) + "^",
        )
    return receipt, rows


def collect(stage, workers):
    lock, previous, receipts = dependencies(stage, runtime=True)
    d.require(1 <= workers <= lock["max_workers"], "worker count")
    path = d.RECEIPTS[stage]
    d.require(not path.exists(), "stage already sealed")
    folder = d.ROOT / stage
    folder.mkdir(exist_ok=True, parents=True)
    function, items = jobs(stage, lock, receipts)
    with logs.locked(folder):
        d.require(not path.exists(), "stage sealed concurrently")
        with (
            records.ActiveTimer(folder) as timer,
            ProcessPoolExecutor(
                max_workers=workers,
                mp_context=mp.get_context("spawn"),
                initializer=initialize,
                initargs=(d.ROOT, lock, stage, previous),
            ) as pool,
        ):
            print(f"{stage} · {len(items)} jobs on {workers} workers", flush=True)
            finished = 0
            width = workers * 8
            for start in range(0, len(items), width):
                batch = items[start : start + width]
                jobs_done = pool.map(function, batch)
                for i, result in enumerate(jobs_done, start + 1):
                    if stage == "screen":
                        finished += int(result == d.CASES)
                    if i % max(1, len(items) // 32) == 0 or i == len(items):
                        print(f"{stage} · {i}/{len(items)}", flush=True)
                        timer.checkpoint()
            if stage == "screen" and finished < d.GROUPS:
                d.require(finished == d.GROUPS - 1, "more than one unavailable group")
                d.require(
                    pool.submit(screen, d.GROUPS + 1).result() == d.CASES, "reserve group exhausted"
                )
        receipt, _ = reconstruct(d.ROOT, stage, lock, previous, receipts)
        logs.write(path, receipt)
        print(
            f"{stage} sealed · {receipt['executions']} executions · {receipt['commands']} commands"
        )
