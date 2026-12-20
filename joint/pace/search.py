"""Choose a release rule using only screening and validation insertion scores."""

import random
from dataclasses import asdict

from .. import evolution
from ..policy import require
from .controller import BOUNDS, FEEDBACK, WAIT, Pace

FIXED = ("parent", "wait", "feedback")
SLOTS = 36
RANDOM = 15
FINALISTS = 4


def propose(history, seed):
    slot = len(history)
    if slot < len(FIXED):
        fixed = (None, WAIT, FEEDBACK)[slot]
        return {
            "slot": slot,
            "origin": FIXED[slot],
            "parent": None,
            "pace": None if fixed is None else asdict(fixed),
        }
    rng = random.Random(f"{seed}/{slot}")
    prior = [r["pace"] for r in history]
    require(slot < SLOTS, "screen budget")
    for _ in range(512):
        if slot < len(FIXED) + RANDOM:
            parent = None
            values = {k: rng.randint(*bounds) for k, bounds in BOUNDS.items()}
            # Include simple schedules as well as altered waypoints and new wrist fits.
            if rng.randrange(3) == 0:
                values.update(travel=0, gain10=10, side10=0, up10=0)
        else:
            top = sorted(history[2:], key=evolution.rank)[:4]
            base = rng.choices(top, weights=(4, 3, 2, 1))[0]
            parent = base["slot"]
            values = base["pace"].copy()
            for k in rng.sample(list(BOUNDS), 2):
                lo, hi = BOUNDS[k]
                n = rng.randint(lo, hi - 1)
                values[k] = n + int(n >= values[k])
        if values["wait"] + values["ramp"] > 19 or values in prior:
            continue
        return {
            "slot": slot,
            "origin": "sample" if parent is None else "mutate",
            "parent": parent,
            "pace": asdict(Pace(**values)),
        }
    raise ValueError("No unused timing strategy")


def finalists(screen):
    require(len(screen) == SLOTS, "all timing slots")
    return [*screen[: len(FIXED)], *evolution.elite(screen[len(FIXED) :], FINALISTS)]


def choose(validation):
    require(len(validation) == len(FIXED) + FINALISTS, "seven finalists")
    return {
        "learned": min(validation[len(FIXED) :], key=evolution.rank),
        "preferred": min(validation, key=evolution.rank),
    }
