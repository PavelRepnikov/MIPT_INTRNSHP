"""Cross-check release statistics and the distinction between behavior and attribution."""

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import simulator as sim
from report import check_main, diagnostics
from search import logs
from study import analysis, design
from tests.test_study_analysis import _known


def test_independent_estimation_and_layout_resampling():
    # Synthetic poses and outcomes. No real study data, model or simulator.
    data = _known()
    plan = data["manifest"]["identity"]["plan"]
    reference = analysis.contrasts(data)
    scores = {}
    methods = {t: {} for t in design.TASKS}
    for j in design.jobs(plan):
        panels = [data["test"][j.key], *data["validation"][j.key]["curve"]]
        values = tuple([int(t["outcome"] == "success") for t in p["trials"]] for p in panels)
        scores.setdefault((j.task, j.condition), {})[j.repetition] = values
    for (task, arm), group in scores.items():
        validation = np.array([v[1:] for v in group.values()]).mean(axis=2)
        methods[task][arm] = {
            "test_rate": np.mean([v[0] for v in group.values()]),
            "mean_auc": np.mean(analysis.area(validation, plan["checkpoints"])),
        }
    common, external, matrices = check_main._matrices(plan, scores, {"methods": methods})
    for key, stats in reference.items():
        tasks = design.PRIMARY if key == "ManiSkill" else (key,)
        for a, b in check_main.COMPARISONS:
            pair = stats[f"{a}_minus_{b}"]
            for idx, metric in enumerate(("test", "auc")):
                x, y = [
                    100
                    * np.mean(
                        [matrices[t, a][i][idx] - matrices[t, b][i][idx] for t in tasks], axis=0
                    )
                    for i in [0, 1]
                ]
                check_main._verify_estimate(
                    pair[metric], x, y, external if key == sim.TOOLHANG else common
                )
    broken = {**pair[metric], "effect_pp": pair[metric]["effect_pp"] + 0.1}
    with pytest.raises(ValueError, match="effect"):
        check_main._verify_estimate(broken, x, y, external)


def test_late_improvement_is_not_the_same_as_a_selected_mutation():
    rows = [{"parent": None}, {"parent": None}, {"parent": None}, {"parent": 2}, {"parent": 4}]
    assert diagnostics.lineage(rows, 5) == [2, 4, 5]
    assert diagnostics.lineage(rows, 2) == [2]
    assert diagnostics.lineage(rows, None) == []
    rows[1]["parent"] = 4
    with pytest.raises(ValueError, match="Noncausal"):
        diagnostics.lineage(rows, 4)


def _candidate(slot, firsts):
    return {
        "slot": slot,
        "status": "evaluated",
        "operation": "initialize",
        "policy": str(slot),
        "trials": [
            {
                "seed": i,
                "feedback": {
                    "outcome": "truncated",
                    "diagnosis": {
                        "reached": [],
                        "first": phase,
                        "stable": True,
                        "clearance": {"result": "redirect"},
                    },
                },
            }
            for i, phase in enumerate(firsts)
        ],
    }


def test_eligibility_veto_unused_and_retries():
    rows = [
        _candidate(1, ["place", "place", "grasp", "grasp"]),
        _candidate(2, ["place", "place", None, "transport"]),
    ]
    rows.extend(
        {"slot": i, "operation": op, "status": "invalid", "edit": {"anchor": 2}}
        for i, op in enumerate(("mutate", "repair", "mutate"), start=3)
    )
    rows.append(_candidate(6, ["place", "place", "grasp"]))
    items = list(diagnostics._opportunities(SimpleNamespace(key="job"), rows, [2, 3]))
    assert [r["earlier_veto"] for r in items] == [True, False, False]
    assert [r["times_used_as_parent"] for r in items] == [0, 2, 0]
    assert [r["flag"] for r in items] == [False, True, True]
    summary = diagnostics._opstats(items)
    assert summary["eligible"] == 2
    assert summary["eligible_last"] == summary["eligible_used"] == 1


def test_missing_trial_keeps_assignment_and_failure_labels(tmp_path):
    counter = Counter()
    path = tmp_path / "1.json"
    job = SimpleNamespace(task=sim.PROCEDURAL, key="a")
    ep = diagnostics._episode(path, job.task, 1, "invalid", "search", counter)
    assert ep["outcome"] == "unattempted"
    logs.write(path, {"interrupted": True})
    ep = diagnostics._episode(path, job.task, 1, "interrupted", "search", counter)
    assert ep["outcome"] == "interrupted"
    assert counter["assigned"] == 2 and counter["recorded"] == 0
    with pytest.raises(ValueError, match="Missing episode"):
        diagnostics._episode(tmp_path / "2.json", job.task, 2, "evaluated", "search", counter)


def test_private_alignment_does_not_replace_public_failure():
    job = SimpleNamespace(task=sim.PROCEDURAL, key="a")
    ep = {
        "outcome": "truncated",
        "steps": 200,
        "events": {"aligned": 156},
        "diagnosis": {"driver_steps": {"place": 10}, "first": "grasp", "reached": ["perceive"]},
    }
    stats = Counter()
    row = diagnostics._trial(job, {"slot": 1, "status": "evaluated"}, 9, ep, None, stats)
    assert row["first"] == "grasp" and row["aligned"] == 156 and not row["arrival"]
    assert stats["target_label_early"] == stats["place_called_no_lift"] == 1


def test_interrupted_search_counts_only_discarded_compute(tmp_path):
    base = tmp_path / "dispatch" / "search" / "job/slots/0002" / "batch-000"
    main = tmp_path / "search" / "job/slots/0002"
    base.mkdir(parents=True)
    main.mkdir(parents=True)
    logs.write(
        base / "intent.json",
        {"batch": {"path": "job/slots/0002", "key": "job", "scenes": [1, 2, 3, 4]}},
    )
    record = {
        "episode": {"actions": [0, 1], "elapsed_s": 1},
        "cost": {"ik_calls": 3, "geometry_s": 0.2},
    }
    for i in [1, 3]:
        logs.write(base / f"{i}.json", {"record": record})
    logs.write(main / "1.json", record)
    logs.write(main / "2.json", {"interrupted": True})
    result = diagnostics._recovery(tmp_path)
    assert [r["status"] for r in result] == ["recorded", "lost", "discarded", "unreturned"]
    assert sum(r["ik_calls"] for r in result if r["status"] == "discarded") == 3
