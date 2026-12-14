"""An offline wiring check using unmodified archived replies on reused development seeds."""

import json
import tarfile
from functools import lru_cache
from pathlib import Path

from evaluator import simulator as sim
from search import logs

from . import design

ID = "rehearsal"
ARCHIVES = design.PROJECT / "experiments/results/discovery"
INITIAL = {
    sim.PEG: [(1116, 1), (1116, 2), (1116, 3), (1117, 1), (1117, 2)],
    sim.PROCEDURAL: [(802, 1), (802, 2), (803, 1), (803, 2), (801, 1)],
    sim.TOOLHANG: [(802, 1), (802, 2), (801, 1), (801, 2), (803, 2)],
}
PATCH = {
    sim.PEG: {"grasp": (1116, 4), "place": (1116, 5), "transport": (1117, 4)},
    sim.PROCEDURAL: {"grasp": (802, 3), "transport": (801, 3)},
    sim.TOOLHANG: {"grasp": (802, 3), "perceive": (803, 4)},
}


def plan():
    groups = []
    panels = {}
    for idx, task in enumerate(design.TASKS):
        groups.append(
            {
                "task": task,
                "block": 1,
                "repetition": 1,
                "seed": INITIAL[task][0][0],
                "order": list(design.METHODS[idx:] + design.METHODS[:idx]),
            }
        )
        panels[task] = {
            "search": [0, 2, 43] if task == sim.PEG else [0, 1],
            "validation": [4, 5],
            "test": [20, 21] if task == sim.PEG else [8, 9],
        }
    points = [3, 5]
    limits = design.budget(groups, panels, 5, points)
    for k in ("live_call_cap", "completion_token_cap", "request_byte_cap"):
        limits[k] = 0
    return {
        "id": ID,
        "slots": 5,
        "founders": design.FOUNDERS,
        "elite_size": 2,
        "checkpoints": points,
        "panels": panels,
        "groups": groups,
        "budget": limits,
        "redirect_probability": {sim.PEG: 2 / 7, sim.PROCEDURAL: 0.5, sim.TOOLHANG: 0.5},
    }


@lru_cache
def _bank():
    wanted = {
        Path(f"searches/{t}/{s}/phase/slots/{i:04d}/response.json"): (t, s, i)
        for t in design.TASKS
        for s, i in [*INITIAL[t], *PATCH[t].values()]
    }
    bank = {}
    for name in ("peg-mechanism", "object-discovery"):
        with tarfile.open(ARCHIVES / f"{name}.tar.xz", "r:xz") as tar:
            for info in tar:
                key = wanted.get(Path(info.name))
                if key is not None:
                    data = json.load(tar.extractfile(info))
                    if data.pop("checksum") != logs.digest(data) or key in bank:
                        raise ValueError("Invalid fixture record")
                    bank[key] = data["generation"]
    if len(bank) != len(wanted):
        raise ValueError("Missing development fixtures")
    return bank


def fixture(job, request):
    """Match the response shape only. This is deliberately not a scored comparison."""
    slot = request["slot"]
    original = INITIAL[job.task][slot - 1]
    phase = request.get("edit", {}).get("allowed")
    seed, index = PATCH[job.task].get(phase, original)
    return _bank()[job.task, seed, index]
