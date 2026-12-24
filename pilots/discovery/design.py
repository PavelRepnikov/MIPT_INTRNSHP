"""Allocate unseen starts, fork identical histories and define the only billable slots."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from benchmarks import splits
from evaluator import simulator as sim

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "deepseek-discovery-01"
ROOT = PROJECT / "runs" / ID
LOCK = HERE / "registration.json"
STAGES = ("prefix", "fork", "validation", "test")
RECEIPTS = {stage: HERE / (stage + ".json") for stage in STAGES}
TASKS = {"peg": sim.PEG, "kits": sim.PROCEDURAL, "assembly": sim.ASSEMBLY, "hang": sim.TOOLHANG}
ARMS = ("local", "transfer")
CHOICES = ("initial", "prefix", *ARMS, "local_v0", "transfer_v0")
SIZES = {"train": 6, "validation": 16, "test": 128}
RNG = 2026122091
BOOTSTRAP = {"rng": 2026122092, "draws": 10000}
REQUESTS = 60
PREFIX = 5
ROUNDS = 10
FOUNDERS = 2
VARIANTS = 3
MAX_BYTES = 112 * 1024
MAX_TOKENS = 6144


def check(ok, what):
    if not ok:
        raise ValueError(f"Check failed for {what}")


@dataclass(frozen=True)
class Slot:
    key: str
    arm: str
    turn: int

    @property
    def name(self):
        return f"{self.key}-{self.arm}-{self.turn:02d}"

    def history(self):
        return [
            Slot(self.key, "prefix" if r <= PREFIX else self.arm, r).name
            for r in range(1, self.turn)
        ]

    def peers(self):
        if self.arm != "transfer":
            return {}
        return {
            k: [Slot(k, "prefix", r).name for r in range(1, PREFIX + 1)]
            for k in TASKS
            if k != self.key
        }


def schedule():
    """Counterbalance which post-fork prompt is sent first within each task."""
    slots = []
    for turns in (range(1, PREFIX + 1), range(PREFIX + 1, ROUNDS + 1)):
        for i, k in enumerate(TASKS):
            for r in turns:
                order = ARMS if (r + i) % 2 == 0 else ARMS[::-1]
                for arm in ("prefix",) if r <= PREFIX else order:
                    slots.append(Slot(k, arm, r))
    check(len(slots) == len({s.name for s in slots}) == REQUESTS, "paid slots")
    return slots


def slots_for(stage, k):
    check(k in TASKS and stage in STAGES, "stage or task")
    return [
        s
        for s in schedule()
        if s.key == k
        and ((stage == "prefix" and s.arm == "prefix") or (stage == "fork" and s.arm != "prefix"))
    ]


def layouts():
    old = json.loads(splits.MANIFEST.read_bytes())["scenes"]
    used = set(range(128))
    boards = {splits.kit_for_seed(seed, 512) for seed in used}
    for task, parts in old.items():
        for group in parts.values():
            used.update(group)
            if task == sim.PROCEDURAL:
                boards.update(splits.kit_for_seed(s, 512) for s in group)
    rng = np.random.default_rng(RNG)
    fresh = {}
    for k in TASKS:
        fresh[k] = {"boards": {}}
        for phase, n in SIZES.items():
            accepted = []
            for _ in range(50000):
                seed = int(rng.integers(128, 2**31))
                if seed in used:
                    continue
                if k == "kits":
                    board = splits.kit_for_seed(seed, 512)
                    if board in boards:
                        continue
                    boards.add(board)
                    fresh[k]["boards"][str(seed)] = board
                accepted.append(seed)
                used.add(seed)
                if len(accepted) == n:
                    break
            check(len(accepted) == n, "unseen starts")
            fresh[k][phase] = accepted
    return fresh


def plan():
    return {
        "id": ID,
        "tasks": TASKS,
        "sizes": SIZES,
        "rng": RNG,
        "bootstrap": BOOTSTRAP,
        "arms": list(ARMS),
        "choices": list(CHOICES),
        "prefix": PREFIX,
        "founders": FOUNDERS,
        "slots": [s.name for s in schedule()],
        "max_requests": REQUESTS,
        "max_body_bytes": MAX_BYTES,
        "max_output_tokens": MAX_TOKENS,
        "horizon": {k: sim.HORIZONS[task] for k, task in TASKS.items()},
        "max_simulator_assignments": {
            "training": REQUESTS * VARIANTS * SIZES["train"],
            "validation": REQUESTS * VARIANTS * SIZES["validation"],
            "test": len(TASKS) * len(CHOICES) * SIZES["test"],
        },
        "layouts": layouts(),
    }
