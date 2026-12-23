from collections import Counter

import pytest

from retention import analysis, export, figures


def test_costs_include_both_members_of_the_pair():
    rows = [
        {
            "generation": generation,
            "calls": 2 * generation,
            "unit": key,
            "arm": arm,
            "assignments": 12 + generation * 36,
        }
        for generation in range(4)
        for key in range(10)
        for arm in figures.ARMS
    ]
    assert len(figures.points(rows)) == 8
    rows[-1]["assignments"] -= 1
    with pytest.raises(ValueError, match="shared training cost"):
        figures.points(rows)


def test_published_recommendation_counts_and_source_votes():
    rows = analysis.table(export.OUT, "descent")
    diff = [t for t in rows if t["different"]]
    assert len(rows) == 60 and len(diff) == 38
    assert sum(t["reported"] == t["recommended"] for t in diff) == 33
    assert Counter(t["code_vote"] for t in diff) == {
        "other": 15,
        "missing": 4,
        "tie": 5,
        "recommended": 14,
    }
    assert len(figures.evidence(rows).axes) == 1
    assert len(figures.pipeline().axes) == 1
