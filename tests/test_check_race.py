from random import Random

import pytest

from report import check_race, race_eval
from tests.test_race import group


def test_independent_ledger_audit_rechecks_every_allocation_and_tie():
    rng = Random(601)
    for k in range(2, 11):
        g = group(k)
        for i in range(15):
            g["checkpoints"] = [1 if i % 2 else 2, 1]
            obs = [[rng.random() < 0.05 for _ in range(20)] for s in range(k)]
            for rule in race_eval.RULES[:-1]:
                result = check_race.allocation(g, rule, obs, None)

                def choose(slot, n, rows=obs):
                    return rows[slot - 1][n]

                assert race_eval.choose(g, rule, choose) == result


def test_rule_verification_rejects_a_misattributed_screen_or_charge():
    g = group(5)
    plan = {"groups": [g], "panels": {g["task"]: list(range(40))}}
    trials = [
        {
            "task": "peg",
            "policy": f"p{i}",
            "scene": s,
            "outcome": "success" if s % i == 1 else "truncated",
        }
        for i in range(1, 6)
        for s in range(40)
    ]
    values = {(x["task"], x["policy"], x["scene"]): x["outcome"] for x in trials}
    _, rows = race_eval.outcomes(g, plan["panels"]["peg"], values)
    check_race.decisions(plan, trials, rows)
    for change in ({"assessment": 40}, {"allocations": "[]"}, {"cost": 39}, {"slot": 99}):
        with pytest.raises(ValueError, match="screen budget"):
            check_race.decisions(plan, trials, [rows[0] | change, *rows[1:]])
