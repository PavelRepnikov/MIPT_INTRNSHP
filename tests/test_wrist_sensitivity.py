"""Cross-check portable diagnostics without any journal or simulator."""

from itertools import combinations

import pytest

from wrist import audit_tables as audit
from wrist import pooling


def test_pooling_independent_formula_including_many_way_ties():
    for scores in ([0] * 40, list(range(-1, 21)), [0] * 32 + [1] * 4 + [3, 4, 8, 18]):
        for n in pooling.SIZES:
            assert pooling.weights(scores, n) == audit.tier(scores, n)


def test_allocation_counts_both_ties_and_discordant_groups():
    pairs = []
    runs = {}
    delta = [-3, 0, 1, 1, 3, 7, -1]
    flags = [True, False, True, False, False, True, True]
    for i, (change, choose) in enumerate(zip(delta, flags, strict=True), 1):
        pairs.append(
            {
                "rep": i,
                "arm": "phase",
                "edit_arrivals": [1, int(choose) + 1, None],
                "choice": "phase" if choose else "fresh",
            }
        )
        runs[i, "phase"] = {"wins": 5 + change}
        runs[i, "fresh"] = {"wins": 5}
    result = audit.allocate(pairs, runs, "phase", len(delta))
    totals = [sum(t) + 35 for t in combinations(delta, 4)]
    picked = 35 + sum(v for v, f in zip(delta, flags, strict=True) if f)
    assert result == {
        "rule": picked,
        "random": pytest.approx(sum(totals) / len(totals)),
        "above": sum(v > picked for v in totals),
        "below": sum(v < picked for v in totals),
        "tied": totals.count(picked),
        "allocations": len(totals),
        "edits": 4,
    }
    pairs[1]["choice"] = "phase"
    with pytest.raises(ValueError, match="founder decision"):
        audit.allocate(pairs, runs, "phase", len(delta))


def test_help_and_harm_recovered_from_layout_matched_pairs():
    record = {
        "full": "a",
        "hide_peg": "b",
        "calls": "1",
        "status": "probe",
        "full_native": "3",
        "hidden_native": "2",
        "full_only": "2",
        "hidden_only": "1",
        "net": "1",
        "useful": "True",
    }
    scenes = list(range(4))
    trials = {
        (p, s): {"outcome": "success" if s in win else "truncated"}
        for p, win in (("a", [0, 1, 2]), ("b", [0, 3]))
        for s in scenes
    }
    assert audit.recovery(record, trials, scenes) == 3
    with pytest.raises(ValueError, match="matched wins"):
        audit.recovery({**record, "full_only": "1", "hidden_only": "0"}, trials, scenes)
    with pytest.raises(ValueError, match="masked policy"):
        audit.recovery({**record, "hide_peg": "a"}, trials, scenes)
    absent = {
        **record,
        "calls": "0",
        "status": "absent",
        "hide_peg": "",
        "hidden_native": "3",
        "net": "0",
        "full_only": "0",
        "hidden_only": "0",
        "useful": "False",
    }
    assert audit.recovery(absent, trials, scenes) == 3
