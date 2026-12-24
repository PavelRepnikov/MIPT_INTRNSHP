"""Exact probabilities for choosing one deployable program from several searches.

No simulator, recorded outcome or provider is needed. A score of -1 denotes
an empty search. The keys are (repetition, method), not unique source hashes.
"""

from collections import Counter
from fractions import Fraction
from functools import lru_cache
from math import comb

EDITS = ("phase", "wrist")
ARMS = (*EDITS, "fresh")
RULES = (*ARMS, "phase_rule", "phase_random", "wrist_rule", "wrist_random")


def ways(n, k):
    return comb(n, k) if 0 <= k <= n else 0


def fixed(scores, k):
    """Count ties between the focal winner and j of the other k - 1 draws."""
    n = len(scores)
    if not 1 <= k <= n:
        raise ValueError("Invalid group size")
    result = {}
    worse = 0
    for value, tied in sorted(Counter(scores.values()).items()):
        result[value] = sum(
            Fraction(ways(tied - 1, j) * ways(worse, k - 1 - j), (j + 1) * comb(n, k))
            for j in range(k)
        )
        worse += tied
    return {key: result[v] for key, v in scores.items()}


@lru_cache(maxsize=2048)
def focal(others, target, edit, k, m):
    """Count focal wins over size-k subsets and size-m edit allocations.

    Other repetitions are either outside the subset or contribute exactly
    one continuation. A higher score rules out the focal winner. Allocation
    choices outside the subset are counted only at the end.
    """
    n = len(others) + 1
    counts = Counter({(0, 0, 0): 1})
    for pair in others:
        changed = Counter()
        for (size, total_edits, ties), count in counts.items():
            if size < k - 1:
                for arm, value in enumerate(pair):
                    if value <= target:
                        changed[size + 1, total_edits + arm, ties + (value == target)] += count
        counts.update(changed)
    denominator = comb(n, k) * comb(n, m)
    return sum(
        Fraction(count * ways(n - k, m - edit - total_edits), (ties + 1) * denominator)
        for (size, total_edits, ties), count in counts.items()
        if size == k - 1
    )


def randomized(pairs, k, m):
    """Return unconditional masses for the (fresh, edit) alternatives at each repetition."""
    n = len(pairs)
    if not 1 <= k <= n or not 0 <= m <= n or any(len(p) != 2 for p in pairs):
        raise ValueError("Invalid allocation")
    result = []
    for i, pair in enumerate(pairs):
        others = tuple(sorted(pairs[:i] + pairs[i + 1 :]))
        result.append(tuple(focal(others, v, j, k, m) for j, v in enumerate(pair)))
    return result


def distribution(scores, routes, k):
    """Return winner masses and entry probabilities for charging the full search cost."""
    reps = sorted({i for i, _ in scores})
    n = len(reps)
    if (
        set(scores) != {(i, arm) for i in reps for arm in ARMS}
        or set(routes) != {(i, arm) for i in reps for arm in EDITS}
        or any(type(v) is not int or not -1 <= v <= 20 for v in scores.values())
        or any(v not in (arm, "fresh") for (_, arm), v in routes.items())
        or not 1 <= k <= n
    ):
        raise ValueError("Incomplete or inconsistent panel")
    picked, entered = {}, {}

    def add(name, keys):
        picked[name] = fixed({key: scores[key] for key in keys}, k)
        entered[name] = dict.fromkeys(keys, Fraction(k, n))

    for arm in ARMS:
        add(arm, [(i, arm) for i in reps])
    for arm in EDITS:
        chosen = [(i, routes[i, arm]) for i in reps]
        add(arm + "_rule", chosen)
        m = sum(method == arm for _, method in chosen)
        pairs = [(scores[i, "fresh"], scores[i, arm]) for i in reps]
        name = arm + "_random"
        picked[name], entered[name] = {}, {}
        for i, (fresh, edit) in zip(reps, randomized(pairs, k, m), strict=True):
            picked[name][i, "fresh"] = fresh
            picked[name][i, arm] = edit
            entered[name][i, "fresh"] = Fraction(k * (n - m), n * n)
            entered[name][i, arm] = Fraction(k * m, n * n)

    for name in RULES:
        if sum(picked[name].values()) != 1 or sum(entered[name].values()) != k:
            raise ArithmeticError("Incomplete assignment mass")
        if any(not 0 <= p <= entered[name][key] <= 1 for key, p in picked[name].items()):
            raise ArithmeticError("Invalid deployment probability")
    return picked, entered


def select(repetitions, scores, routes, rng):
    """Apply the proposed rule to distinct repetitions and break validation ties uniformly."""
    if not repetitions or len(set(repetitions)) != len(repetitions):
        raise ValueError("Use distinct searches")
    candidates = [(i, routes[i, "wrist"]) for i in repetitions]
    best = max(scores[key] for key in candidates)
    return rng.choice([key for key in candidates if scores[key] == best])
