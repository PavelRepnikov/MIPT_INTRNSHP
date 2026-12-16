"""The probability of winning is different from the probability of being paid for."""

import random
from fractions import Fraction
from itertools import combinations
from math import comb

import pytest

from evaluator import simulator as sim
from wrist import deploy, deployment_results, mixture, pooling, protocol


def enumerate_choices(pairs, k, m):
    """Literal reference. Enumerate labels, subsets and the full set of ties."""
    n = len(pairs)
    denom = comb(n, k) * comb(n, m)
    total = [[Fraction(0), Fraction(0)] for _ in pairs]
    for edited in combinations(range(n), m):
        for subset in combinations(range(n), k):
            scores = {i: pairs[i][i in edited] for i in subset}
            best = max(scores.values())
            ties = [i for i in subset if scores[i] == best]
            for i in ties:
                total[i][i in edited] += Fraction(1, denom * len(ties))
    return list(map(tuple, total))


@pytest.mark.parametrize(
    "pairs",
    [
        [(0, 0)] * 5,
        [(1, 0), (2, 0), (1, 3), (-1, 0), (2, 2), (0, -1)],
        [(-1, -1), (-1, -1), (0, -1)],
        [(0, 3)],
    ],
)
def test_exact_mixed_ties_match_all_allocations(pairs):
    n = len(pairs)
    for k in range(1, n + 1):
        for m in range(n + 1):
            p = mixture.randomized(pairs, k, m)
            assert p == enumerate_choices(pairs, k, m)
            assert sum(a + b for a, b in p) == 1


def choices():
    scores = {(i, arm): (i * j) % 4 for i in range(1, 7) for j, arm in enumerate(mixture.ARMS, 1)}
    routes = {(i, a): a if i in (1, 3) else "fresh" for a in mixture.EDITS for i in range(1, 7)}
    return scores, routes


def test_charged_group_and_deployment_probabilities_are_distinct():
    scores, routes = choices()
    p, q = mixture.distribution(scores, routes, 4)
    for rule in mixture.RULES:
        assert sum(p[rule].values()) == 1 and sum(q[rule].values()) == 4
    for a in mixture.EDITS:
        assert sum(w for (_, arm), w in q[a + "_random"].items() if arm == a) == Fraction(4, 3)
        assert sum(w for (_, arm), w in q[a + "_rule"].items() if arm == a) == Fraction(4, 3)
        assert p[a] == mixture.fixed({k: v for k, v in scores.items() if k[1] == a}, 4)
    assert p["wrist_rule"].get((2, "wrist"), 0) == 0
    assert (2, "fresh") in p["wrist_rule"]
    with pytest.raises(ValueError, match="Incomplete"):
        mixture.distribution(scores, {}, 4)


def test_select_reads_validation_only_and_requires_distinct_searches():
    scores, routes = choices()
    scores[2, "wrist"] = 20  # an ineligible continuation
    scores[1, "wrist"] = -1
    scores[2, "fresh"] = 6
    assert mixture.select([1, 2, 3, 4], scores, routes, random.Random(1)) == (2, "fresh")
    with pytest.raises(ValueError, match="distinct"):
        mixture.select([1, 1], scores, routes, random.Random(7))


def test_same_reused_source_cancels_missing_positions():
    rows = [
        {"rep": i, "arm": "phase", "policy": p} for i, p in [(1, "a"), (2, "a"), (3, "b"), (4, "c")]
    ]
    a = {(1, "phase"): Fraction(1, 3), (3, "phase"): Fraction(2, 3)}
    b = {(2, "phase"): Fraction(1, 3), (4, "phase"): Fraction(2, 3)}
    lo, hi = deployment_results.missing_bound(rows, {"a": 12, "b": 3, "c": 1}, a, b, 20)
    assert lo == pytest.approx(-10 / 3) and hi == 10


def test_plan_only_reads_frozen_fields_and_reuses_identical_policies():
    scores, routes = choices()
    frozen = [
        {"rep": i, "arm": a, "slot": 1, "policy": f"program{i}", "job": f"{a}{i}", "score": v}
        for (i, a), v in scores.items()
    ]
    for a in mixture.ARMS:
        sample = [r for r in frozen if r["arm"] == a]
        for k in deploy.SIZES:
            p = pooling.weights([r["score"] for r in sample], k)
            for r, w in zip(sample, p, strict=True):
                r[f"weight_{k}"] = str(w)
    decisions = [{"rep": i, "arm": a, "choice": v} for (i, a), v in routes.items()]
    p, plan = deploy.prepare(frozen, decisions)
    assert len(p) == 18 and len(plan) == 6
    assert (p, plan) == deploy.prepare(
        [{**r, "outcome": "success", "wins": 99} for r in frozen], decisions
    )
    frozen[0]["weight_4"] = "1"
    with pytest.raises(ValueError, match="priority"):
        deploy.prepare(frozen, decisions)


def test_no_panel_or_search_seed_reuse():
    layout_ids = deploy.layouts()
    earlier = protocol.schedule()
    assert len(set(layout_ids)) == len(layout_ids) == 128
    forbidden = protocol.excluded() | set(earlier["probe_layouts"])
    for seq in earlier["panels"][sim.PEG].values():
        forbidden.update(seq)
    forbidden.update(g["seed"] for g in earlier["groups"])
    assert not forbidden.intersection(layout_ids)


def test_unrecorded_and_duplicate_outcomes_do_not_count_as_failures():
    plan = {"scenes": [1, 2], "schedule": [{"policy": "a"}], "episodes": 2}
    one = {"scene": 1, "policy": "a", "outcome": "success"}
    with pytest.raises(ValueError, match="count"):
        deployment_results.outcomes(plan, [one])
    with pytest.raises(ValueError, match="count"):
        deployment_results.outcomes(plan, [one, one])
    with pytest.raises(ValueError, match="assignments"):
        deployment_results.outcomes(plan, [one, {**one, "scene": 3}])
    wins, lost = deployment_results.outcomes(
        plan, [one, {**one, "scene": 2, "outcome": "interrupted"}]
    )
    assert wins == {"a": [1, 0], None: [0, 0]} and lost == {"a": 1, None: 0}
