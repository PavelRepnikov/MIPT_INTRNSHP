"""Deterministic proposals and decisions. No simulator or API access."""

import random
from dataclasses import asdict, replace

from .policy import BLOCKS, BOUNDS, START, Recipe, require

METHODS = ("joint", "staged", "blind")
SLOTS = 19
FINALISTS = 3
POLISH = 16


def rank(row):
    """Use only the number of native insertions, errors and commands on wins."""
    return (-row["wins"], row["errors"], row["win_steps"], row["slot"])


def elite(rows, count):
    ordered = []
    used = set()
    for r in sorted(rows, key=rank):
        if r["policy"] not in used:
            used.add(r["policy"])
            ordered.append(r)
        if len(ordered) == count:
            break
    return ordered


def blind(seed):
    """No model. A domain-informed prior in the identical strategy language."""
    rng = random.Random(seed)
    return Recipe(
        rear_pct=rng.randint(30, 75),
        floor_mm=rng.choice([0, rng.randint(44, 72)]),
        height10=rng.choice([0, rng.randint(-10, 10)]),
        gap_mm=rng.randint(28, 62),
        via_mm=rng.randint(40, 88),
        carry=rng.randint(10, 16),
        settle=rng.randint(12, 21),
        ramp=rng.randint(8, 15),
        extra_mm=rng.randint(-3, 10),
        looks=rng.choice([0, 1, 1, 2]),
        lead=rng.randint(3, 8),
        side10=rng.choice([0, rng.randint(-12, 12)]),
        up10=rng.choice([0, rng.randint(-12, 12)]),
    ).effective()


def order(seed):
    names = list(BLOCKS)
    random.Random(seed).shuffle(names)
    return names


def mutate(parent, seed, used, *, blocks=tuple(BLOCKS), fine=False):
    """Change one setting in each allowed block. Never spend a mutation on a duplicate."""
    rng = random.Random(seed)
    for _ in range(512):
        changes = {}
        for block in blocks:
            choices = list(BLOCKS[block])
            if not parent.looks and block == "align":
                choices.remove("lead")
            key = rng.choice(choices)
            low, high, width = BOUNDS[key]
            old = getattr(parent, key)
            if fine:
                width = max(1, (width + 1) // 2)
            step = rng.randint(1, width) * rng.choice([-1, 1])
            val = old + step if low <= old + step <= high else old - step
            if key == "floor_mm" and old == 0:
                val = rng.randint(44, 72)
            if key == "looks" and old == 0:
                val = rng.choice([1, 2])
            changes[key] = val
        child = replace(parent, **changes).effective()
        if child not in used:
            require(set(child.changed(parent)) == set(blocks), "mutated blocks")
            return child
    raise ValueError("Numerical neighborhood exhausted")


def local(seed, rows, *, blocks=tuple(BLOCKS), fine=False, candidates=None):
    """Select from the three best unique policies with rank weights 3, 2 and 1."""
    choices = elite(rows if candidates is None else candidates, 3)
    rng = random.Random(str(seed) + "/rank")
    pick = rng.choices(choices, weights=[3, 2, 1][: len(choices)], k=1)[0]
    parent = Recipe(**pick["recipe"])
    used = {Recipe(**r["recipe"]) for r in rows}
    return pick["slot"], mutate(parent, seed, used, blocks=blocks, fine=fine)


def propose(method, seed, founders, rows):
    """Three positions per founder, followed by nine rank-selected improvements."""
    slot = len(rows)
    require(method in METHODS and 0 <= slot < SLOTS and len(founders) == 3, "search slot")
    key = f"joint/{seed}/{slot}"
    if not slot:
        return START, None, "initial"
    if slot <= 9:
        i, step = divmod(slot - 1, 3)
        founder = founders[i]
        if method == "staged":
            # A neutral intermediate need not survive selection. All three blocks
            # can still be tested together in the third position.
            name = order(f"{seed}/start/{i}")[step]
            parent = rows[-1] if step else rows[0]
            return Recipe(**parent["recipe"]).splice(founder, name), parent["slot"], "add_" + name
        if not step:
            return founder, 0, "blind" if method == "blind" else "proposal"
        pick = min(rows[-step:], key=rank)
        used = {Recipe(**r["recipe"]) for r in rows}
        child = mutate(Recipe(**pick["recipe"]), key, used, fine=step == 2)
        return child, pick["slot"], "nearby"
    index, step = divmod(slot - 10, 3)
    if method == "staged":
        blocks = (order(f"{seed}/edit/{index}")[step],)
    else:
        blocks = tuple(BLOCKS)
    parent, child = local(key, rows, blocks=blocks, fine=index == 2)
    return child, parent, "mutate"


def plan_slot(method, seed, founders, history):
    child, parent, kind = propose(method, seed, founders, history)
    return record(child, history, parent, kind)


def record(child, history, parent, kind):
    changed = child.changed(Recipe(**history[parent]["recipe"])) if parent is not None else []
    return {
        "slot": len(history),
        "origin": kind,
        "parent": parent,
        "changed": changed,
        "recipe": asdict(child),
    }
