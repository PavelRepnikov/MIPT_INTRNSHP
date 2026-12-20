"""Match robot resets and bind each paid simulation to one program and one layout."""

import fcntl
import hashlib
import random
from concurrent.futures import FIRST_COMPLETED, wait
from multiprocessing.util import Finalize

import numpy as np

from benchmarks import splits
from evaluator import protocol, sandbox
from evaluator import simulator as sim
from search import logs
from search.resets import MAX_ROUNDED_CHANNELS, MatchedStarts

from . import design as d
from . import sensors
from .design import check

_env = None
MAX_WORKERS = 6


class Paused(RuntimeError):
    """Stop between trials and leave a resumable journal."""


class PairedReset(MatchedStarts):
    def reset(self, *, seed, options):
        with (self.path.parent / ".locks" / str(seed)).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return super().reset(seed=seed, options=options)


def initialize(key):
    global _env
    _env = sim.make_env(d.TASKS[key], False)
    Finalize(None, _env.close, exitpriority=1)


def capture(env, frames, binding, source):
    check(sandbox.identifier(source) == binding["policy"], "program bytes")
    check(env.spec.id == d.TASKS[binding["task"]], "environment")
    seed = binding["seed"]
    result = sensors.evaluate(PairedReset(env, frames), source, seed, probe=binding["probe"])
    if binding["task"] == "kits":
        check(int(env.unwrapped.kit_id) == splits.kit_for_seed(seed, 512), "physical board")
    return result


def path_for(folder, policy, seed):
    return folder / "episodes" / str(seed) / (policy.removeprefix("candidate:") + ".json")


def dispatch(folder, frames, binding, source):
    """Charge an interrupted attempt without replaying it for a better outcome."""
    path = path_for(folder, binding["policy"], binding["seed"])
    if path.exists():
        previous = logs.read(path)
        check(previous["binding"] == binding, "resume binding")
        if "result" not in previous:
            logs.write(path, {**previous, "result": None})
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    logs.write(path, {"binding": binding})
    data = capture(_env, frames, binding, source)
    logs.write(path, {"binding": binding, "result": data})
    return True


def reset(frames, seed):
    data = (frames / "starts" / f"{seed}.bin").read_bytes()
    check(
        len(data) == 96 + protocol.frame_size(False)
        and hashlib.sha256(data[32:]).digest() == data[:32],
        "reset checksum",
    )
    return data[32:96].decode("ascii"), hashlib.sha256(data[96:]).hexdigest()


def inspect(packet, binding, start):
    check(packet["binding"] == binding, "trial binding")
    result = packet["result"]
    ep = result["episode"]
    task = d.TASKS[binding["task"]]
    n = len(ep["actions"])
    cap = sim.HORIZONS[task]
    check(
        result["policy"] == binding["policy"] and result["policy_timeout_s"] == sensors.LIMIT,
        "policy",
    )
    check(
        (ep["task"], ep["seed"], ep["limit"]) == (task, binding["seed"], cap),
        "task, scene and budget",
    )
    check(len(ep["state_hashes"]) == n + 1 and n <= cap, "trajectory length")
    if n:
        values = np.asarray(ep["actions"])
        check(
            values.shape == (n, 7)
            and np.isfinite(values).all()
            and abs(values).max() <= 1
            and np.array_equal(values, values.astype(np.float32)),
            "commands",
        )
    check(all(type(x) is int and 1 <= x <= n for x in ep["milestones"].values()), "event timing")
    physical = logs.digest([result["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
    check((physical, ep["reset_sensor_hash"]) == start, "matched start")
    capture = result["capture"]
    count = capture["rounded_channels"]
    check(
        0 <= count <= MAX_ROUNDED_CHANNELS
        and ((count == 0) == (capture["raw_sensor_sha256"] == start[1])),
        "reset rounding",
    )
    outcome = ep["outcome"]
    check(
        result["success"] is (outcome == "success") and outcome != "interrupted", "native success"
    )
    if outcome == "success":
        check(n > 0, "nonempty success")
    elif outcome in sensors.FAULTS:
        check(not ep["terminated"] and not ep["truncated"], "worker failure")
    elif outcome == "terminated":
        check(ep["terminated"], "early terminal miss")
    else:
        check(n == cap and (outcome == "truncated") == ep["truncated"], "horizon")
    notes = result["notes"]
    check((notes is not None) == binding["probe"], "probe assignment")
    if notes is not None:
        check(notes["status"] in {"matched", "unavailable", "diverged"}, "probe status")
        events = notes["events"]
        check(not events or notes["status"] == "matched", "untrusted probe")
        ticks = [e[0] for e in events]
        check(ticks == sorted(set(ticks)) and all(0 <= t < n for t in ticks), "probe steps")
    return sensors.public(result)


def first_difference(a, b):
    if a is None or b is None:
        return None
    n = min(len(a), len(b))
    if n:
        diff = (np.abs(np.array(a[:n]) - np.array(b[:n])) > 1e-5).any(axis=1)
        if diff.any():
            return int(np.argmax(diff))
    return n if len(a) != len(b) else None


class Book:
    """One deterministic ledger per task and stage, independent of dispatch order."""

    def __init__(self, root, stage, key, seeds, previous, excluded=(), pool=None, timer=None):
        self.root = root
        self.folder = root / stage / key
        self.frames = root / "frames" / key
        self.stage = stage
        self.key = key
        self.seeds = seeds
        self.previous = self.head = previous
        self.excluded = set(excluded)
        self.pool = pool
        self.timer = timer
        self.cache = {}
        self.starts = {}
        self.layouts = {}
        self.assigned = self.commands = self.faults = self.interrupted = self.rounded = 0
        self.probes = self.lost_probes = 0
        self.seconds = self.shadow_seconds = 0.0
        self.simulator = None

    def _submit(self, missing):
        if self.pool is None or not missing:
            return
        work = list(missing.values())
        rng = random.Random(f"{self.stage}/{self.key}/{self.assigned}")
        rng.shuffle(work)
        futures = set()
        sent = done = executed = 0
        while done < len(work):
            if (self.root / "PAUSE").exists():
                for future in futures:
                    future.result()
                raise Paused("Drained in-flight episodes")
            while sent < len(work) and len(futures) < MAX_WORKERS:
                futures.add(self.pool.submit(dispatch, self.folder, self.frames, *work[sent]))
                sent += 1
            results, futures = wait(futures, return_when=FIRST_COMPLETED)
            for future in results:
                executed += int(future.result())
            prev = done
            done += len(results)
            if done // 18 != prev // 18 or done == len(work):
                self.timer.checkpoint()
                if executed:
                    print(
                        f"{self.stage} {self.key} · {done}/{len(work)} checked · "
                        f"{executed} new · {len(self.cache) + done} distinct",
                        flush=True,
                    )

    def _read(self, binding):
        seed = binding["seed"]
        packet = logs.read(path_for(self.folder, binding["policy"], seed))
        check(packet["binding"] == binding, "episode request")
        result = packet["result"]
        if result is None:
            self.interrupted += 1
            return {"result": "interrupted", "steps": 0}, None, logs.digest(packet)
        if seed not in self.starts:
            self.starts[seed] = reset(self.frames, seed)
        evidence = inspect(packet, binding, self.starts[seed])
        ep = result["episode"]
        if self.simulator is None:
            self.simulator = result["simulator"]
        check(result["simulator"] == self.simulator, "simulator identity")
        if seed not in self.layouts:
            check(ep["layout_hash"] not in self.excluded, "disjoint physical layouts")
            self.layouts[seed] = ep["layout_hash"]
            self.excluded.add(ep["layout_hash"])
        check(self.layouts[seed] == ep["layout_hash"], "layout repeat")
        self.commands += len(ep["actions"])
        self.faults += int(evidence["result"] in sensors.FAULTS)
        self.rounded += int(result["capture"]["rounded_channels"] != 0)
        self.seconds += ep["elapsed_s"]
        if binding["probe"]:
            self.probes += 1
            self.lost_probes += int(result["notes"]["status"] != "matched")
            self.shadow_seconds += result["notes"]["seconds"]
        actions = ep["actions"] if self.stage in ("prefix", "fork") else None
        return evidence, actions, logs.digest(packet)

    def measure(self, candidates, *, probe=False):
        missing = {}
        for source in candidates.values():
            policy = sandbox.identifier(source)
            for seed in self.seeds:
                key = policy, seed
                if key not in self.cache:
                    binding = {
                        "previous": self.previous,
                        "stage": self.stage,
                        "task": self.key,
                        "policy": policy,
                        "seed": seed,
                        "probe": probe,
                    }
                    missing[key] = (binding, source)
        self._submit(missing)
        for key, (binding, _) in missing.items():
            self.cache[key] = self._read(binding)
        result = {}
        traces = []
        for name, source in candidates.items():
            policy = sandbox.identifier(source)
            items = [self.cache[policy, seed] for seed in self.seeds]
            result[name] = [x[0] for x in items]
            if self.stage in ("prefix", "fork"):
                traces.append([x[1] for x in items])
            self.head = logs.digest([self.head, name, policy, [x[2] for x in items]])
            self.assigned += len(items)
        diff = [
            [first_difference(a, b) for a, b in zip(traces[0], actions, strict=True)]
            for actions in traces[1:]
        ]
        return result, diff

    def summary(self):
        actual = set((self.folder / "episodes").rglob("*.json"))
        expected = {path_for(self.folder, p, s) for p, s in self.cache}
        check(expected == actual, "exact episode ledger")
        return {
            "assigned": self.assigned,
            "distinct": len(self.cache),
            "commands": self.commands,
            "faults": self.faults,
            "interrupted": self.interrupted,
            "rounded": self.rounded,
            "probes": self.probes,
            "lost_probes": self.lost_probes,
            "episodes_digest": self.head,
            "episode_seconds": round(self.seconds, 6),
            "probe_seconds": round(self.shadow_seconds, 6),
            "simulator": self.simulator,
            "layouts": {str(k): v for k, v in self.layouts.items()},
        }
