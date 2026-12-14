"""Known paired effects, missing data, shape strata and units of uncertainty."""

import numpy as np
import pytest

from evaluator import simulator as sim
from study import analysis, design, estimates, workflow


def _panel(seeds, wins, checkpoint):
    return {
        "checkpoint": checkpoint,
        "slot": checkpoint,
        "policy": "fixed",
        "wins": wins,
        "trials": [
            {"scene": s, "outcome": "success" if i < wins else "truncated", "events": {}}
            for i, s in enumerate(seeds)
        ],
    }


def _known():
    # Synthetic identifiers in the development range. No simulator or API access.
    cfg = design.main_plan()
    cfg["panels"] = {
        t: {
            "search": list(range(8)),
            "validation": list(range(8, 28)),
            "test": list(range(28, 128)),
        }
        for t in design.TASKS
    }
    data = {"manifest": {"identity": {"plan": cfg}}, "validation": {}, "test": {}}
    for j in design.jobs(cfg):
        task = cfg["panels"][j.task]
        scores = {"clearance": [0, 10], "phase": [5, 0]}.get(j.condition, [0, 0])
        curve = [
            _panel(task["validation"], v, k)
            for k, v in zip(cfg["checkpoints"], scores, strict=True)
        ]
        selected = workflow.choose(curve)
        data["validation"][j.key] = {"curve": curve, "selected": selected}
        shift = 10 if j.repetition % 2 else -10
        per_method = {
            sim.PEG: {"clearance": 30 + shift, "phase": 20, "fresh": 15},
            sim.PROCEDURAL: {"clearance": 20 - shift, "phase": 24, "fresh": 27},
            sim.TOOLHANG: {"clearance": 100},
        }
        wins = per_method[j.task].get(j.condition, 0)
        data["test"][j.key] = _panel(task["test"], wins, selected["checkpoint"])
    return data


def test_equal_task_weights_match_repetitions_and_keep_toolhang_separate():
    data = _known()
    estimates_ = analysis.contrasts(data, draws=500)
    c = "clearance_minus_phase"
    first = estimates_["ManiSkill"][c]
    # Opposite deviations in the two tasks cancel exactly within each block.
    assert first["test"]["blocks_pp"] == pytest.approx([3] * 30)
    assert first["test"]["paired_95_pp"] == [-100, 100]
    assert first["test"]["bootstrap_95_pp"] == pytest.approx([3, 3])
    assert first["test"]["crossed_95_pp"][0] < first["test"]["crossed_95_pp"][1]
    assert first["auc"]["effect_pp"] == pytest.approx(-6.25)
    assert estimates_[sim.PEG][c]["test"]["effect_pp"] == pytest.approx(10)
    assert estimates_[sim.PROCEDURAL][c]["test"]["effect_pp"] == pytest.approx(-4)
    assert estimates_[sim.TOOLHANG][c]["test"]["effect_pp"] == 100
    assert estimates_[sim.TOOLHANG][c]["test"]["n"] == 5
    new = estimates_["ManiSkill"]["phase_minus_fresh"]["test"]
    assert new["effect_pp"] == pytest.approx(1)
    assert estimates_ == analysis.contrasts(data, draws=500)


def test_auc_uses_prefix_max_and_an_explicit_zero_at_the_origin():
    assert analysis.area([1, 0], [5, 10]) == pytest.approx(0.75)
    assert analysis.area([0.3, 1], [2, 5]) == pytest.approx(0.45)
    with pytest.raises(ValueError, match="Incomplete"):
        analysis.area([1], [1, 2])


def test_test_layouts_and_frozen_programs_must_match():
    data = _known()
    panel = next(iter(data["test"].values()))
    panel["trials"].reverse()
    with pytest.raises(ValueError, match="layouts"):
        analysis.contrasts(data, draws=100)
    panel["trials"].reverse()
    panel["slot"] = 999
    with pytest.raises(ValueError, match="frozen"):
        analysis.contrasts(data, draws=100)


def test_shape_multiplicities_and_asymmetric_uncertainty():
    cfg = design.main_plan()
    task = sim.PROCEDURAL
    for stage, n in [("validation", 1), ("test", 5)]:
        strata = analysis._strata(task, cfg["panels"][task][stage])
        assert np.bincount(strata).tolist() == [n] * 20
        weights = estimates.resample(np.random.default_rng(42), len(strata), 50, strata)
        for label in set(strata):
            assert (weights[:, np.asarray(strata) == label].sum(axis=1) == n).all()
    x = np.array([0] * 29 + [75])
    counted = estimates.estimate(x, estimates.resample(np.random.default_rng(1), 30, 10000))
    assert counted["ties"] == 29 and counted["effect_pp"] == 2.5
    assert counted["leave_one_out_pp"][-1] == 0
    assert counted["hoeffding_95_pp"] == pytest.approx([2.5 - 49.59285, 2.5 + 49.59285], abs=0.01)


def test_latest_available_tie_and_empty_denominators():
    earlier = _panel([0, 1], 0, 5)
    later = _panel([0, 1], 0, 10)
    assert workflow.choose([later, earlier])["slot"] == 10
    assert workflow.choose([earlier, {**later, "policy": None}])["slot"] == 5
    for t in later["trials"]:
        t["outcome"] = "interrupted"
    assert workflow.choose([earlier, later])["slot"] == 5
    assert workflow.choose([later]) == {"checkpoint": None, "slot": None, "policy": None}
    assert analysis.progress(earlier["trials"])["completion_given_assembly"]["rate"] is None
    recorded = [
        {"outcome": "truncated", "events": {"assembled": 2, "lost_assembly": 3}},
        {"outcome": "success", "events": {"assembled": 1, "hanging": 6}},
        {"outcome": "truncated", "events": {}},
    ]
    table = analysis.progress(recorded)
    assert table["events"]["lost_assembly"] == 1
    assert table["completion_given_assembly"] == {"numerator": 1, "denominator": 2, "rate": 0.5}


def test_video_examples_use_registered_order_and_only_completed_trials():
    from study.tables import _examples

    def row(scene, outcome, rep=1, **rest):
        return {
            "task": sim.PEG,
            "job": f"peg/{rep}/phase",
            "policy": "fixed",
            "method": "phase",
            "repetition": rep,
            "panel": "test",
            "scene": scene,
            "outcome": outcome,
            **rest,
        }

    examples = _examples(
        [
            row(1, "success", 2),
            row(2, "truncated", 2),
            row(3, "success", panel="validation"),
            row(4, "empty"),
            row(5, "interrupted"),
            row(13, "success"),
            row(7, "success"),
            row(19, "policy_error"),
            row(9, "truncated"),
        ]
    )
    assert examples[sim.PEG]["phase"]["failure"]["scene"] == 19
    assert examples[sim.PEG]["phase"]["success"]["scene"] == 13
    assert examples[sim.TOOLHANG]["fresh"] == {"success": None, "failure": None}
