"""Fixed scene budgets, ranking and seeded parent selection."""

import json
import random
from dataclasses import dataclass

from benchmarks import splits
from evaluator import simulator as sim

TASKS = (*sim.WARMUPS, sim.PEG, sim.PROCEDURAL, sim.TOOLHANG)
IDEAS = (
    "Favor simple robust geometry and a compact motion schedule.",
    "Use feedback to guard transitions and handle occasional missing observations.",
    "Consider alternative grasp orientations and a fallback camera view.",
)


@dataclass(frozen=True)
class Config:
    task: str
    slots: int
    seed: int = 202601
    split: str = "development"
    scenes: tuple[int, ...] = ()
    founders: int = 2
    elite_size: int = 5
    max_tokens: int = 4096

    def __post_init__(self):
        if self.task not in TASKS or self.split not in ("development", "search"):
            raise ValueError("Unknown task or split")
        if not 0 <= self.seed < 2**32:
            raise ValueError("Search seed must be an unsigned 32-bit integer")
        if min(self.slots, self.founders, self.elite_size, self.max_tokens) < 1:
            raise ValueError("Slots, founder count, archive size and token cap must be positive")
        if self.split == "search":
            manifest = json.loads(splits.MANIFEST.read_text())
            if self.task not in manifest["scenes"]:
                raise ValueError("Warm-ups have development scenes only")
            seeds = tuple(manifest["scenes"][self.task]["search"])
            if self.scenes and tuple(self.scenes) != seeds:
                raise ValueError("The search split is frozen")
        else:
            seeds = tuple(self.scenes) or (0, 1, 2, 3)
            if any(type(s) is not int or not 0 <= s < splits.DEVELOPMENT_END for s in seeds):
                raise ValueError("Use only development scenes 0 through 127")
        if len(seeds) != len(set(seeds)) or not 1 <= len(seeds) <= 8:
            raise ValueError("Use one to eight distinct scenes")
        object.__setattr__(self, "scenes", seeds)


def archive(history, capacity):
    """Retain the best representative of each observed action stream."""
    eligible = (row for row in history if row["status"] == "evaluated")
    ranked = sorted(eligible, key=lambda x: (-x["successes"], -x["progress"], x["slot"]))
    best = {}
    for row in ranked:
        best.setdefault(row["behavior"], row["slot"])
        if len(best) == capacity:
            break
    return list(best.values())


def select(config, history):
    """Decisions depend on the slot index, never on a process-global RNG."""
    slot = len(history) + 1
    if history and history[-1]["status"] in ("invalid", "duplicate", "failed"):
        return "repair", history[-1], ""
    elites = archive(history, config.elite_size)
    if slot <= config.founders or not elites:
        return "initialize", None, IDEAS[(config.seed + slot - 1) % len(IDEAS)]
    rng = random.Random(f"{config.seed}/{slot}")
    weights = range(len(elites), 0, -1)
    parent = rng.choices(elites, weights=weights, k=1)[0]
    return "mutate", history[parent - 1], ""


def summary(config, history):
    elites = archive(history, config.elite_size)
    return {
        "completed": len(history),
        "charged_scenes": len(history) * len(config.scenes),
        "simulator_calls": sum(row["simulator_calls"] for row in history),
        "steps": sum(t["feedback"]["steps"] for row in history for t in row["trials"]),
        "proposals": sum(row["usage"] is not None for row in history),
        "unknown_usage": sum(row["usage"] is None for row in history),
        "input_tokens": sum(row["usage"]["input"] for row in history if row["usage"]),
        "output_tokens": sum(row["usage"]["output"] for row in history if row["usage"]),
        "elites": elites,
        "best_program": f"slots/{elites[0]:04d}/program.py" if elites else None,
    }
