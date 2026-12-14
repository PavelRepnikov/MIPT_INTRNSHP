"""Tests inspect the allocation only. No official rollout or provider call."""

import csv
import json
from collections import Counter

import numpy as np
import pytest

from benchmarks import splits
from evaluator import simulator as sim
from search import engine, logs, population
from search.repair import rules
from study import design, estimates, pilots, power


def test_frozen_panel_sizes_costs_and_multiplicity():
    plan = design.main_plan()
    assert plan["panels"] == json.loads(splits.MANIFEST.read_text())["scenes"]
    groups = plan["groups"]
    assert Counter(g["task"] for g in groups) == dict(zip(design.TASKS, [30, 30, 5], strict=True))
    assert len({g["seed"] for g in groups}) == len(groups)
    assert all(sorted(g["order"]) == sorted(design.METHODS) for g in groups)
    assert len({tuple(g["order"]) for g in groups}) > 20
    jobs = list(design.jobs(plan))
    assert len(jobs) == len({j.key for j in jobs}) == 325
    assert {j.scenes for j in jobs} == {tuple(p["search"]) for p in plan["panels"].values()}
    assert not any(hasattr(j, "test") or hasattr(j, "validation") for j in jobs)
    assert plan["budget"] == {
        "actions": 15_400_000,
        "episodes": 71_500,
        "proposal_slots": 3250,
        "live_call_cap": 2470,
        "completion_token_cap": 2470 * 4096,
        "request_byte_cap": 2470 * 65536,
        "attributed_token_cap": 3250 * 4096,
        "search": 26_000,
        "validation": 13_000,
        "test": 32_500,
        "groups": 65,
        "searches": 325,
    }
    assert design.allocation(50, range(10, 51, 10))[sim.PEG] == 9
    assert plan["budget"]["episodes"] + 2 * 5 * 220 > design.MAX_EPISODES


def test_random_arm_only_depends_on_slot_task_seed_and_probability():
    for job in design.jobs(design.main_plan()):
        if job.condition != "random":
            continue
        assert job.redirect_probability == (2 / 7 if job.task == sim.PEG else 0.5)
        for slot in range(4, 11):
            toss = rules.random_draw(job, slot)
            for flag in (True, False):
                evidence = {
                    "phase": "place",
                    "redirect": flag,
                    "first_failures": {"place": 8},
                    "grasp_votes": 8 if flag else 0,
                }
                expected = "grasp" if toss < job.redirect_probability else "place"
                assert rules.allowed(job, evidence, slot) == expected
                for earlier in ("transport", "grasp", "perceive", None):
                    assert rules.allowed(job, dict(evidence, phase=earlier), slot) == earlier


@pytest.mark.parametrize("task", design.TASKS)
def test_all_arms_start_with_the_same_three_rotated_requests(task, tmp_path):
    jobs = [j for j in design.jobs(design.main_plan()) if j.task == task and j.repetition == 1]
    requests = []
    for job in jobs:
        rows = []
        history = []
        for slot in range(1, 4):
            request = engine._request(tmp_path, job, history)
            assert request["operation"] == "initialize" and request["parent"] is None
            rows.append(logs.digest(request))
            history.append({"slot": slot, "status": "invalid"})
        requests.append(rows)
        if job.condition == "fresh":
            for slot in range(4, 11):
                req = engine._request(tmp_path, job, history)
                assert req["operation"] == "initialize" and req["parent"] is None
                assert "Previous proposal" not in req["body"]["messages"][1]["content"]
                history.append({"slot": slot, "status": "invalid"})
        else:
            assert population.select(job, history)[0] == "repair"
    assert len(set(map(tuple, requests))) == 1 and len(set(requests[0])) == 3


def test_estimation_unit_and_degenerate_fallback():
    avg, lo, hi, fixed = estimates.interval([[5, 5, 5], [1, 2, 3]])
    assert avg.tolist() == [5, 2]
    assert fixed.tolist() == [True, False]
    assert (lo[0], hi[0]) == (-100, 100)
    assert hi[1] == pytest.approx(2 + 4.30265273 / np.sqrt(3))
    assert lo[1] == pytest.approx(4 - hi[1])
    rng = np.random.default_rng(77)
    strata = [3, 5, 3, 9]
    freq = estimates.resample(rng, 4, 1000, strata)
    assert (freq[:, [1, 3]] == 1).all()
    assert (freq[:, 0] + freq[:, 2] == 2).all()
    assert set(freq[:, 0]) == {0, 1, 2}
    with pytest.raises(ValueError):
        estimates.interval([3, np.nan])


def test_planning_artifacts_keep_ties_and_the_known_imbalance():
    data = pilots.development()
    assert data["final_minus_five"]["zero"] == 21
    assert data["controlled_clearance_minus_phase"]["short"]["zero"] == 5
    assert data["sibling_grasp_minus_place"]["zero"] == 17
    assert data["changed"]["1116"]["tie_20"] < 1e-8
    assert data["changed"]["1122"]["tie_20"] == pytest.approx((84 * 83) / (104 * 103))
    cfg = json.loads((power.ARTIFACTS / "planning.json").read_text())
    assert cfg["development"] == data
    assert cfg["budget"]["10"]["limits"] == design.main_plan()["budget"]
    with (power.ARTIFACTS / "power.csv").open() as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 60
    assert {int(r["repetitions"]) for r in rows} == {9, 30, 60, 120}
    for r in rows:
        assert abs(float(r["target_pp"]) - float(r["mean_pp"])) < 0.25
        if r["case"] == "collapse":
            assert float(r["cover"]) == 1 and float(r["reject_either"]) == 0
        if r["case"] == "rare_peg" and int(r["repetitions"]) == 30 and float(r["target_pp"]) == 5:
            assert float(r["detect_positive"]) < 0.8
