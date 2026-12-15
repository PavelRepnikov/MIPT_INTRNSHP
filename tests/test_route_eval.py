"""An unused backup contributes zero difference, never an assumed absolute rate."""

import numpy as np
import pytest

from report import rank_eval
from report import route_eval as route
from search import logs
from study import design


def sample():
    p = logs.read(route.route_plan.PLAN)
    boards = [{"seed": 12, "missing_target": False}, {"seed": 3, "missing_target": True}]
    jobs = {j.key: j for j in design.jobs(design.main_plan()) if j.task == route.TASK}
    cases = [
        {**r, "scene": b["seed"], "outcome": "truncated", "events": {}}
        for r in rank_eval.schedule(p["pairs"], jobs)
        for b in boards
    ]
    return p["pairs"], boards, cases


def test_selector_uses_only_public_target_availability(monkeypatch):
    for expected in [None, {"target": None}, {"target": np.eye(4)}]:

        def fit(obs, part, value=expected):
            assert obs == "camera" and part == "piece"
            return value

        monkeypatch.setattr(route.vision, "landmarks", fit)
        assert route.missing_target("camera") == (expected is None or expected["target"] is None)


def test_switch_preserves_known_branch_and_can_make_performance_worse():
    pairs, boards, cases = sample()
    original = next(r for r in pairs if r["changed"])["original"]["policy"]
    for r in cases:
        if r["policy"] == original:
            r["outcome"] = "success"
            r["events"] = {"lifted": 12, "aligned": 96}
        else:
            r["outcome"] = "policy_error"
    rows = route.compare(pairs, cases, boards)
    assert rows[0]["switch_native"] == 1 and rows[1]["switch_native"] == 0
    assert rows[1]["switch_fault"] == 1 and rows[0]["switch_fault"] == 0
    assert rows[0]["switch_milestone"] == 1 and rows[1]["switch_milestone"] == 0
    raw, estimates = route.summarize(pairs, rows, boards)
    assert len(rows) == 46 and len(raw) == 36
    for name, e in estimates.items():
        by_metric = {r["metric"]: r for r in raw if r["contrast"] == name and r["target"] == "all"}
        for k, r in by_metric.items():
            assert e[k]["effect_pp"] == pytest.approx(
                100 * (r["left_total"] - r["right_total"]) / 300
            )
    assert estimates["switch_minus_keep"]["native"]["effect_pp"] < 0


def test_incomplete_costs_are_rejected():
    pairs, boards, cases = sample()
    with pytest.raises(ValueError, match="Repeated"):
        route.compare(pairs, cases + cases[:1], boards)
    with pytest.raises(ValueError, match="Missing"):
        route.compare(pairs, cases[1:], boards)
    with pytest.raises(ValueError, match="Unmatched"):
        route.compare(pairs, cases + [{**cases[0], "scene": 111}], boards)
    rows = route.compare(pairs, cases, boards)
    with pytest.raises(ValueError, match="Missing matched"):
        route.summarize(pairs[:-1], rows, boards)
    with pytest.raises(ValueError, match="Missing backup"):
        route.summarize(pairs, rows[:-1], boards)
    raw, summary = route.summarize(pairs, rows, boards)
    assert all(
        stats["effect_pp"] == 0 and stats["ties"] == 30
        for v in summary.values()
        for stats in v.values()
    )
    assert all(item["left_only"] == item["right_only"] == 0 for item in raw)
