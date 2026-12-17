from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from recovery import metrics
from recovery import protocol as p

WIN = "success"
LOSS = "truncated"
ERR = "policy_error"


def block(slot):
    before = [ERR, LOSS, WIN, ERR]
    return {
        "slot": slot,
        "gate": {"usual": "no_reduction", "context": "adopt", "masked": "unavailable"},
        "test": {
            "parent": before,
            "usual": [WIN, LOSS, LOSS, LOSS],
            "context": [WIN, LOSS, WIN, LOSS],
            "masked": ["unavailable"] * 4,
        },
        "diagnostic": {
            "parent": [ERR, WIN] + [LOSS] * 6,
            "usual": [ERR, WIN] + [LOSS] * 6,
            "context": [WIN, WIN] + [LOSS] * 6,
            "masked": ["unavailable"] * 8,
        },
        "partial": True,
        "missing_target": True,
    }


def test_deploy_or_keep_parent_and_keep_uncounted_gaps_visible():
    sample = block(1)
    result = metrics.estimate([sample])
    assert result["primary"]["effect_pp"] == 25
    assert result["secondary"]["effect_pp"] == 50
    assert result["direct_success"]["effect_pp"] == 25
    assert result["deployed"]["masked"] == result["deployed"]["parent"]
    assert result["deployed"]["usual"] == result["deployed"]["parent"]
    assert result["direct"]["masked"]["parent_fault_unobserved"] == 2
    assert result["direct"]["usual"]["wins_lost"] == 1
    assert result["deployed"]["context"]["parent_fault_to_success"] == 1
    assert result["deployed"]["context"]["parent_fault_to_clean_failure"] == 1
    assert result["deployed"]["masked"]["fault_persisted"] == 2
    assert result["policies"]["context"]["adopted_repaired_retaining_wins"] == 1
    assert result["primary"]["student_95_pp"] is None
    assert metrics.estimate([])["parents"] == 0


def test_identical_rows_do_not_get_spurious_precision():
    rows = [block(i) for i in range(5)]
    for row in rows:
        row["gate"]["context"] = "lost_success"
    result = metrics.estimate(rows)
    assert result["primary"]["tied"] == 5
    assert result["primary"]["two_sided_p"] == 1.0
    for stat in ("parent_bootstrap_pp", "crossed_bootstrap_pp", "student_95_pp"):
        assert result["primary"][stat] is None
    assert result["deployed"]["usual"]["faults"] == 10
    assert result["direct"]["usual"]["faults"] == 0


def test_keep_joint_outcomes_for_omissions_and_crossed_draws():
    diff = np.array([[1, 1, 1], [0, 0, -1], [0, 1, 0]])
    a = metrics.contrast(diff)
    assert a == metrics.contrast(diff)
    assert a["effect_pp"] == pytest.approx(100 / 3)
    assert a["net_by_parent"] == [3, -1, 1]
    assert (a["better"], a["tied"], a["worse"]) == (2, 0, 1)
    for axis, kind in ((0, "parent"), (1, "layout")):
        values = [np.delete(diff, i, axis=axis).mean() * 100 for i in range(3)]
        assert a[f"omit_{kind}_pp"] == pytest.approx([min(values), max(values)])
    assert a["student_95_pp"][0] < a["effect_pp"] < a["student_95_pp"][1]
    assert a["parent_bootstrap_pp"] != a["crossed_bootstrap_pp"]


def test_no_truncation_of_outcomes_on_fallback_and_bound_interruption():
    rows = [block(1), block(2)]
    rows[0]["test"]["usual"] = [WIN] * 4
    rows[1]["test"]["usual"] = [WIN] * 4
    rows[1]["test"]["context"][0] = "interrupted"
    result = metrics.estimate(rows)
    assert result["primary"]["effect_pp"] == 12.5
    assert result["primary"]["interruption_bounds_pp"] == [12.5, 25.0]
    assert result["direct_success"]["effect_pp"] == -62.5
    assert result["secondary"]["effect_pp"] == 50
    assert result["secondary"]["interruption_bounds_pp"] == [37.5, 50]
    assert result["deployed"]["usual"]["exceptions"] == 4


def test_randomization_counts_match_every_swap():
    for values in ([3, -2, 3, 7, 0, 2, -1], [1] * 6, [0] * 6, [-7, 1, 0, 0, 2]):
        observed = abs(sum(values))
        n = sum(
            abs(sum(x * s for x, s in zip(values, sign, strict=True))) >= observed
            for sign in product((-1, 1), repeat=len(values))
        )
        assert metrics.randomization(values)["two_sided_p"] == n / (2 ** len(values))
    assert metrics.randomization([1] * 6)["two_sided_p"] == 0.03125


def test_invalid_coverage_rejected():
    sample = block(1)
    with pytest.raises(ValueError, match="independent parent"):
        metrics.estimate([sample, deepcopy(sample)])
    sample["gate"]["masked"] = "adopt"
    with pytest.raises(ValueError, match="deployed source"):
        metrics.estimate([sample])
    for arm in p.ARMS:
        example = block(2)
        del example["gate"][arm]
        with pytest.raises(ValueError, match="arm coverage"):
            metrics.estimate([example])
