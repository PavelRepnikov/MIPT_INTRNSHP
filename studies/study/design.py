"""The fixed main schedule. Only the search panel crosses the proposal boundary."""

import json
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from benchmarks import splits
from evaluator import simulator as sim
from search import population
from search.repair import rules

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ID = "autonomous-v1"
PRIMARY = (sim.PEG, sim.PROCEDURAL)
TASKS = (*PRIMARY, sim.TOOLHANG)
METHODS = (*rules.METHODS, "fresh")
FOUNDERS = 3
MAX_TOKENS = 4096
MAX_BYTES = 65536
MAX_EPISODES = 72_000
MAX_PROPOSALS = 6_000
SLOTS = 10
CHECKPOINTS = (5, 10)
TOOL_REPEATS = 5
USEFUL_PP = 5
BOOTSTRAP = 10_000
BOOT_SEED = 2026121411
ORDER_SEED = 2026121409


def allocation(slots, checkpoints):
    """Fixed primary task weights and five separate external replications."""
    per_run = 8 * slots + 20 * len(checkpoints) + 100
    groups = min(MAX_EPISODES // per_run, MAX_PROPOSALS // slots) // len(METHODS)
    n = (groups - TOOL_REPEATS) // len(PRIMARY)
    if n < 2:
        raise ValueError("Insufficient independent groups")
    return {**dict.fromkeys(PRIMARY, n), sim.TOOLHANG: TOOL_REPEATS}


def _groups(repeats):
    rng = random.Random(ORDER_SEED)
    n = repeats[sim.PEG]
    # Spread the external replications across the collection period.
    external = {1 + i * n // repeats[sim.TOOLHANG]: i + 1 for i in range(repeats[sim.TOOLHANG])}
    for block in range(1, n + 1):
        tasks = [*PRIMARY, *([sim.TOOLHANG] if block in external else [])]
        rng.shuffle(tasks)
        for task in tasks:
            rep = block if task in PRIMARY else external[block]
            seed = 202700 + 1000 * TASKS.index(task) + rep
            order = list(METHODS)
            rng.shuffle(order)
            yield {"block": block, "task": task, "repetition": rep, "seed": seed, "order": order}


def budget(groups, panels, slots, checkpoints):
    counts = Counter()
    for group in groups:
        task = group["task"]
        m = len(group["order"])
        counts["groups"] += 1
        counts["searches"] += m
        counts["proposal_slots"] += m * slots
        counts["live_call_cap"] += FOUNDERS + m * (slots - FOUNDERS)
        for key in ("search", "validation", "test"):
            evaluations = {"search": slots, "validation": len(checkpoints), "test": 1}[key]
            size = len(panels[task][key]) * evaluations * m
            counts[key] += size
            counts["episodes"] += size
            counts["actions"] += size * sim.HORIZONS[task]
    counts["completion_token_cap"] = counts["live_call_cap"] * MAX_TOKENS
    counts["request_byte_cap"] = counts["live_call_cap"] * MAX_BYTES
    counts["attributed_token_cap"] = counts["proposal_slots"] * MAX_TOKENS
    return dict(counts)


def main_plan():
    panels = json.loads(splits.MANIFEST.read_text())["scenes"]
    if tuple(sorted(panels)) != tuple(sorted(TASKS)) or any(
        {k: len(v) for k, v in p.items()} != splits.SIZES for p in panels.values()
    ):
        raise ValueError("Unexpected official scene allocation")
    flat = [s for p in panels.values() for seeds in p.values() for s in seeds]
    if min(flat) < splits.DEVELOPMENT_END or len(set(flat)) != len(flat):
        raise ValueError("Invalid or overlapping official panels")
    groups = list(_groups(allocation(SLOTS, CHECKPOINTS)))
    return {
        "id": ID,
        "slots": SLOTS,
        "founders": FOUNDERS,
        "elite_size": 2,
        "checkpoints": list(CHECKPOINTS),
        "panels": panels,
        "groups": groups,
        "budget": budget(groups, panels, SLOTS, CHECKPOINTS),
        "order_seed": ORDER_SEED,
        "redirect_probability": {sim.PEG: 10 / 35, sim.PROCEDURAL: 0.5, sim.TOOLHANG: 0.5},
    }


@dataclass(frozen=True)
class Search:
    """Input to the existing proposal, ranking, diagnostic and edit functions."""

    task: str
    seed: int
    repetition: int
    condition: str
    scenes: tuple[int, ...]
    slots: int
    elite_size: int
    redirect_probability: float | None = None
    max_tokens: int = MAX_TOKENS
    # The runner charges an oversize proposal as a rejection before any API call.
    max_prompt_bytes = None
    peg_start = None

    @property
    def founders(self):
        # Every fresh sample is an independent initialization, even after errors.
        return self.slots if self.condition == "fresh" else FOUNDERS

    @property
    def camera_clearance(self):
        return self.task == sim.PEG

    placement_entry = rank_arrivals = camera_clearance

    @property
    def prompt_profile(self):
        return population.JAW_PROFILE if self.task == sim.PEG else population.OBJECT_PROFILE

    @property
    def key(self):
        return f"{self.task}/{self.seed}/{self.condition}"


def jobs(plan):
    for group in plan["groups"]:
        task = group["task"]
        for method in group["order"]:
            yield Search(
                task,
                group["seed"],
                group["repetition"],
                method,
                tuple(plan["panels"][task]["search"]),
                plan["slots"],
                plan["elite_size"],
                plan["redirect_probability"][task] if method == "random" else None,
            )
