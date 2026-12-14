"""An identical-policy pair contributes zero without imputed absolute rates."""

from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from report import rank_eval
from study import design


def job(task, method, *, changed=True):
    return {
        "job": f"{task}/1/{method}",
        "repetition": 1,
        "changed": changed,
        "original": {"slot": 1, "policy": "a"},
        "alternative": {"slot": 2 if changed else 1, "policy": "b" if changed else "a"},
    }


def pair_data():
    pairs = [job(t, m, changed=m == "phase") for t in design.TASKS for m in ("phase", "fresh")]
    panels = {t: [0, 1] for t in design.TASKS}
    cases = [
        {
            "task": t,
            "policy": p,
            "scene": s,
            "events": {"frame_lifted" if t == sim.TOOLHANG else "lifted": 4} if p == "b" else {},
            "outcome": "success" if s == 0 and p == "b" else "truncated",
        }
        for t in design.TASKS
        for p in "ab"
        for s in panels[t]
    ]
    return pairs, cases, panels


def test_all_jobs_and_layouts_accounted_for():
    pairs, cases, panels = pair_data()
    rows = rank_eval.comparisons(pairs, cases, panels)
    assert rows[0]["original_native"] == 0 and rows[0]["native_delta_pp"] == 50
    assert rows[1]["original_native"] is None and rows[1]["native_delta_pp"] == 0
    report = rank_eval.summarize(rows)
    for result in report.values():
        assert result["native"]["effect_pp"] == 25
        assert result["lift"]["effect_pp"] == 50
        assert result["lift"]["paired_95_pp"] == [-100.0, 100.0]
        assert result["arms"]["phase"]["native_contribution_pp"] == 25
        assert result["arms"]["fresh"]["different_layout_pairs"] == 0
    with pytest.raises(ValueError, match="Repeated"):
        rank_eval.comparisons(pairs, cases + [cases[0]], panels)
    with pytest.raises(ValueError, match="extra"):
        rank_eval.comparisons(pairs, cases + [{**cases[0], "scene": 10}], panels)


def test_same_sources_run_once_per_task_and_skip_identical_choices():
    pairs = [job(t, m) for t in design.TASKS for m in ("phase", "fresh")]
    jobs = {r["job"]: SimpleNamespace(task=r["job"].split("/")[0]) for r in pairs}
    todo = rank_eval.schedule(pairs, jobs)
    assert len(todo) == 6
    assert {r["task"] for r in todo} == set(design.TASKS)
    assert rank_eval.schedule([job(sim.PEG, "phase", changed=False)], jobs) == []
    with pytest.raises(ValueError, match="Inconsistent"):
        rank_eval.schedule([{**pairs[0], "changed": False}], jobs)


def test_runtime_error_and_lost_attempt_are_not_native_wins():
    v = rank_eval.measure(
        sim.PROCEDURAL,
        [
            {"outcome": "policy_error", "events": {"lifted": 12, "aligned": 13}},
            {"outcome": "interrupted", "events": {}},
        ],
    )
    assert v == {"native": 0, "lift": 1, "milestone": 1, "fault": 1}


def test_incomplete_block_rejected():
    pairs, cases, panels = pair_data()
    rows = rank_eval.comparisons(pairs, cases, panels)
    with pytest.raises(ValueError, match="block"):
        rank_eval.summarize(rows[1:])
