"""Compile integers into a self-contained candidate for the existing worker."""

import inspect
from functools import lru_cache

from evaluator import protocol
from evaluator import simulator as sim

from . import geometry, motion

TASKS = {"kits": sim.PROCEDURAL, "assembly": sim.ASSEMBLY, "hang": sim.TOOLHANG}
PARTS = {"kits": ("piece",), "assembly": ("insert", "cap"), "hang": ("frame", "wrench")}
MODES = {k: "osc" if name in sim.OSC_TASKS else "panda" for k, name in TASKS.items()}
ORIGINAL = {
    "look": 1,
    "contact": 0,
    "height": 0,
    "along": 0,
    "turn": 0,
    "alternate": 0,
    "refit": 0,
    "clear": 20,
    "rise": 0,
    "tempo": 45,
    "stroke": 72,
    "ease": 0,
    "x": 0,
    "y": 0,
    "release": 3,
    "sweep": 0,
    "back": 105,
    "bridge": 0,
    "path": 0,
    "lead": 0,
    "yaw": 0,
}
LIMITS = {
    "look": (0, 2),
    "contact": (0, 5),
    "height": (-6, 8),
    "along": (-90, 90),
    "turn": (0, 2),
    "alternate": (0, 7),
    "refit": (0, 2),
    "clear": (8, 50),
    "rise": (-30, 60),
    "tempo": (0, 90),
    "stroke": (0, 100),
    "ease": (0, 1),
    "x": (-12, 12),
    "y": (-12, 12),
    "release": (-10, 22),
    "sweep": (0, 10),
    "back": (15, 120),
    "bridge": (0, 3),
    "path": (0, 3),
    "lead": (-14, 14),
    "yaw": (-50, 50),
}


def check(condition, label):
    if not condition:
        raise ValueError(f"Cross-task invariant failed: {label}")


def spec(task):
    return PARTS[task], MODES[task]


def length(task):
    parts, mode = spec(task)
    return len(parts) * sum(motion.DURATIONS[mode])


def genome(task, **kwargs):
    return [{**ORIGINAL, **kwargs} for _ in PARTS[task]]


@lru_cache(maxsize=1)
def runtime():
    def body(module):
        text = inspect.getsource(module)
        return "\n".join(
            line
            for line in text.splitlines()
            if not line.startswith(("import numpy", "from .geometry"))
        )

    return body(geometry) + "\n" + body(motion)


def compile_program(task, genes, calibration=True):
    parts, mode = spec(task)
    check(type(calibration) is bool, "calibration")
    check(len(genes) == len(parts), "program length")
    canonical = []
    for row in genes:
        check(isinstance(row, dict) and row.keys() == LIMITS.keys(), "settings")
        for k, (lo, hi) in LIMITS.items():
            check(type(row[k]) is int and lo <= row[k] <= hi, k)
        canonical.append({k: row[k] for k in LIMITS})
    raw = (
        runtime()
        + f"\n_parts = {parts!r}\n_mode = {mode!r}\n_genes = {canonical!r}\n_state = {{}}\n"
        f"def act(obs):\n    return motion(robot,obs,_state,_parts,_mode,_genes,{calibration})\n"
    ).encode()
    check(len(raw) <= protocol.MAX_SOURCE, "source limit")
    return raw
