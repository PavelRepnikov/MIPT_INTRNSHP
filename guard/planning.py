"""Study allocation, challenge panels and deployment choices from declared inputs."""

import random

from .scoring import FAULTS, GAP, WIN, require, stratum

SEEDS = {
    "survey": 2026121823,
    "assessment": 2026121824,
    "parents": 2026121825,
    "panels": 2026121826,
    "priority": 2026121827,
    "rounds": 2026121828,
    "treatment": 2026121829,
    "programs": 2026121830,
    "bootstrap": 2026121831,
}
SURVEY = 256
LIMIT = 24
RESERVE = 1536
POSITIONS = 48000
ROUNDS = 4
ARMS = ("open", "focused")
RULES = ("open", "wrapped", "focused")
LABELS = ("parent", "open", "post", "wrapped", "focused")
CHALLENGE = {"default": 1, "both": 1, "square": 3, "neither": 2}


def shuffled(seed, items):
    out = list(items)
    random.Random(seed).shuffle(out)
    return out


def budget(n, *, demo=False):
    require(0 <= n <= LIMIT, "sample size")
    maximum = 8 if demo else RESERVE
    m = min(maximum, 8 * (POSITIONS // (8 * len(LABELS) * n))) if n else 0
    return {
        "selected": n,
        "layouts": m,
        "calls": 0 if demo else len(ARMS) * ROUNDS * n,
        "requests": len(ARMS) * ROUNDS * n,
        "diagnostics": n * len(RULES) * ROUNDS * 8,
        "assessment": len(LABELS) * n * m,
    }


def assign(measurements, nominated, fresh):
    bins = {k: [] for k in CHALLENGE}
    for item in measurements:
        if item["seed"] in fresh:
            flags = item["available"]
            bins[stratum(flags["target"], flags["square"])].append(item["seed"])
    k = min(4, *(len(bins[tag]) // size for tag, size in CHALLENGE.items()))
    require(k > 0, "challenge coverage")
    chunks = [
        [s for tag, size in CHALLENGE.items() for s in bins[tag][i * size : (i + 1) * size]]
        for i in range(k)
    ]
    order = shuffled(SEEDS["parents"], range(1, len(nominated) + 1))
    rng = random.Random(SEEDS["panels"])
    groups = [0] * len(order)
    panels = [None] * len(order)
    for i, slot in enumerate(order):
        if i % k == 0:
            cycle = rng.sample(range(k), k)
        index = cycle[i % k]
        group = [nominated[slot - 1], *chunks[index]]
        require(len(set(group)) == 8, "eight different challenge scenes")
        rng.shuffle(group)
        panels[slot - 1] = group
        groups[slot - 1] = index
    return {
        "order": order,
        "chunks": chunks,
        "panel_group": groups,
        "panels": panels,
        "assignments": list(range(len(order))),
    }


def admission(slots, eligible):
    require(set(eligible) <= set(slots), "selection pool")
    return [s for s in shuffled(SEEDS["priority"], sorted(slots)) if s in eligible][:LIMIT]


def pairs(selected):
    """One draw of request positions per parent and round, independent of responses."""
    rounds = random.Random(SEEDS["rounds"])
    treatment = random.Random(SEEDS["treatment"])
    schedule = []
    for i in range(1, ROUNDS + 1):
        for slot in rounds.sample(selected, len(selected)):
            order = list(reversed(ARMS)) if treatment.getrandbits(1) else list(ARMS)
            schedule.append({"slot": slot, "round": i, "order": order})
    return schedule


def gate(parent, outcomes):
    require(len(parent) == 8, "complete parent record")
    if len(outcomes) != 8 or GAP in outcomes or "unavailable" in outcomes:
        return "unavailable"
    if any(x == WIN and y != WIN for x, y in zip(parent, outcomes, strict=True)):
        return "lost_success"
    if sum(o in FAULTS for o in outcomes) >= sum(o in FAULTS for o in parent):
        return "no_reduction"
    return "adopt"


def choose(before, proposals):
    """Use a separate gate for each candidate and the unchanged original as fallback."""
    choices = {}
    for rule in RULES:
        viable = []
        for i in range(1, ROUNDS + 1):
            row = proposals[f"{rule}{i}"]
            after = row["outcomes"]
            if gate(before, after) == "adopt":
                require(bool(row["policy"]), "adopted source")
                viable.append((-after.count(WIN), sum(x in FAULTS for x in after), i))
        choices[rule] = min(viable)[2] if viable else 0
    return choices


def deploy(parent, choices, proposals):
    """Post uses the same generation as Open. It does not get to select again."""
    sources = {}
    roles = {"open": "open", "post": "wrapped", "wrapped": "wrapped", "focused": "focused"}
    for label, rule in roles.items():
        i = choices["open" if label == "post" else label]
        name = f"{rule}{i}" if i else "parent"
        policy = proposals[name]["policy"] if i else parent
        require(bool(policy), "deployed policy")
        sources[label] = (name, policy)
    return {"parent": ("parent", parent), **sources}


def test_order(selected, deployments):
    """Randomize actual dispatch order and share only byte-identical programs within a parent."""
    rng = random.Random(SEEDS["programs"])
    rows = []
    for slot in rng.sample(selected, len(selected)):
        mapping = deployments[slot]
        sources = {}
        for label in LABELS:
            name, policy = mapping[label]
            sources.setdefault(policy, name)
        order = list(sources)
        rng.shuffle(order)
        rows.append(
            {
                "slot": slot,
                "entries": {k: mapping[k][1] for k in LABELS},
                "sources": {k: mapping[k][0] for k in LABELS},
                "programs": [
                    {"policy": policy, "source": sources[policy], "name": f"policy{i}"}
                    for i, policy in enumerate(order)
                ],
            }
        )
    return rows
