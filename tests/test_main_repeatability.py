"""Every repeated pair gets checked, even if a shorter first trace would match both."""

from collections import defaultdict

import pytest

from report import repeatability as r
from study import design
from tests.test_runtime_amendment import ep

KEY = ("search", "kit", "candidate:a", 23)


def test_timing_prefix_not_transitive():
    a, b, c = ep(3), ep(5), ep(5)
    c["episode"]["actions"][-1] = -1
    row, mismatches = r.repeated(KEY, {"a": a, "b": b, "c": c})
    assert row["classification"] == "unexplained"
    assert row["runtime_pairs"] == 2
    assert row["unexplained_pairs"] == 1 and len(mismatches) == 3
    assert not row["mixed_success"]


def test_new_native_outcome_counted_without_awarding_credit():
    row, errors = r.repeated(
        KEY, {"a": ep(6), "b": ep(6, seconds=11), "c": ep(7, error=None, outcome="success")}
    )
    assert row["pairs"] == 3 and row["runs"] == 3 and row["distinct_fingerprints"] == 2
    assert row["classification"] == "runtime" and row["mixed_success"]
    assert row["native_wins"] == 1 and len(errors) == 2
    assert all(e["native_changed"] for e in errors)
    assert r.compare(ep(2), ep(2, seconds=9.6)) == "exact"


def test_repeated_layout_must_really_match():
    a = ep(10)
    a["episode"]["seed"] = 43
    with pytest.raises(ValueError, match="layout"):
        r.repeated(KEY, {"a": a, "b": ep(10)})
    with pytest.raises(ValueError, match="multiple"):
        r.repeated(KEY, {"a": ep(10)})


def test_held_out_sample_precedes_choice():
    plan = design.main_plan()
    selected = defaultdict(list)
    for job, scene in r.sample(plan):
        assert scene in plan["panels"][job.task]["test"]
        selected[job.task, job.seed].append(scene)
    assert len(selected) == 65
    assert all(len(set(v)) == 1 and len(v) == 5 for v in selected.values())
    assert len({v[0] for v in selected.values()}) == 65
    assert list(r.sample(plan)) == list(r.sample(design.main_plan()))
