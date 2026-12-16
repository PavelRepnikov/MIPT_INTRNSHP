"""Exercise the fixed-winner comparison without running a candidate or a simulator."""

from collections import Counter

import numpy as np
import pytest

from benchmarks import splits
from evaluator.kits import KIT_COUNT, SHAPES, catalog
from report import check_main, cue_plan, race_plan
from report import portability_eval as score
from report import portability_plan as plan
from search import logs
from study import design


def test_new_resets_exclude_all_earlier_panels_and_keep_board_reserve():
    race = logs.read(race_plan.PLAN)
    resets, rows, reserve, _ = plan.panels(race)
    used = set(range(splits.DEVELOPMENT_END))
    old = {splits.kit_for_seed(s, KIT_COUNT) for s in used}
    forbidden = {x["board"] for x in race["boards"]}
    for task, panels in design.main_plan()["panels"].items():
        for scenes in panels.values():
            used.update(scenes)
            if task == plan.KITS:
                forbidden.update(splits.kit_for_seed(s, KIT_COUNT) for s in scenes)
    for source in (race, logs.read(cue_plan.PLAN)):
        for seeds in source["panels"].values():
            used.update(seeds)
    fresh = {v for group in resets.values() for v in group}
    assert len(fresh) == 400 and not fresh & used
    assert [r["seed"] for r in rows] == resets[plan.KITS]
    assert len(resets[plan.PEG]) == 200
    episodes = catalog()
    for row in rows:
        board = row["board"]
        assert board == splits.kit_for_seed(row["seed"], KIT_COUNT)
        assert row["shape"] == episodes[board]["obj_to_place"]
        assert row["development_board"] == (board in old)
        assert board not in forbidden
        assert (board in old) == (row["panel"] == "comparison" and row["shape"] not in (11, 16))
    assert Counter((r["panel"], r["shape"]) for r in rows) == {
        (k, s): 5 for k in ("primary", "comparison") for s in range(len(SHAPES))
    }
    chosen = Counter(r["board"] for r in rows)
    assert len(chosen) == 40 and set(chosen.values()) == {5}
    unused = set(range(KIT_COUNT)) - set(chosen) - old - forbidden
    assert min(reserve) >= 7 and len(unused) == sum(reserve) == 251
    assert Counter(episodes[b]["obj_to_place"] for b in unused) == dict(enumerate(reserve))


def test_hindsight_and_assessment_results_cannot_change_program_list():
    race = logs.read(race_plan.PLAN)
    rows = check_main.rows(plan.RACE / "choices.csv")
    fixed = plan.fixed_choices(race, rows)
    assert len(fixed) == 720 and len({(r["task"], r["policy"]) for r in fixed}) == 143
    assert all(r["rule"] != "maximum" for r in fixed)
    actual = [r for r in rows if r["rule"] != "maximum"]
    assert fixed == plan.fixed_choices(race, [{**r, "assessment": "changed"} for r in actual])
    with pytest.raises(ValueError, match="missing"):
        plan.fixed_choices(race, actual[1:])
    with pytest.raises(ValueError, match="repeated"):
        plan.fixed_choices(race, [*actual, actual[0]])
    with pytest.raises(ValueError, match="selected program"):
        plan.fixed_choices(race, [{**actual[0], "policy": "changed"}, *actual[1:]])


def comparison():
    # A and B exchange roles in the two screening directions. C wins all layouts.
    choices = [
        {
            "task": plan.PEG,
            "job": "test",
            "method": "phase",
            "repetition": 1,
            "screen": side,
            "rule": rule,
            "policy": policy,
            "slot": ord(policy) - 64,
        }
        for side, policies in zip(plan.SIDES, ("ABC", "BAC"), strict=True)
        for rule, policy in zip(plan.RULES, policies, strict=True)
    ]
    design = {"panels": {plan.PEG: [1, 2]}, "choices": choices}
    trials = [
        {"task": plan.PEG, "scene": i, "policy": p, "outcome": v}
        for p, values in {
            "A": ["interrupted", "success"],
            "B": ["success", "truncated"],
            "C": ["success", "success"],
        }.items()
        for i, v in enumerate(values, 1)
    ]
    return score.evaluate(design, trials)


def test_lost_shared_bit_cancels_and_both_choices_are_averaged():
    rows = comparison()
    summary = score.group(rows)
    assert summary["two"]["wins"] == summary["race"]["wins"] == 2
    assert summary["two"]["n"] == 4
    assert summary["race"]["gain"] == summary["race"]["loss"] == 2
    assert summary["race"]["missing_bounds_pp"] == [0, 0]
    assert summary["all"]["wins"] == 4
    assert summary["all"]["minus_two"]["effect_pp"] == 50
    assert summary["all"]["missing_bounds_pp"] == [25, 50]
    first = score.group(rows, positions=[0], scenes={1})
    second = score.group(rows, positions=[1], scenes={2})
    assert first["all"]["missing_bounds_pp"] == [0, 50]
    assert second["all"]["missing_bounds_pp"] == [50, 50]
    choices, jobs = score.tabulate(rows)
    assert len(choices) == 6 and len(jobs) == 1
    assert jobs[0]["two_missing"] == jobs[0]["race_missing"] == 1
    assert jobs[0]["race_loss"] == 2 and jobs[0]["all_missing"] == 0


def test_shared_resampling_keeps_methods_shapes_and_folds_paired():
    data = {"boards": [{"shape": i % 20} for i in range(200)]}
    rows = []
    for task in design.PRIMARY:
        for i in range(1, 31):
            for m in ("phase", "fresh"):
                for side in plan.SIDES:
                    for rule in plan.RULES:
                        # Race improves phase and harms fresh by the same amount.
                        # All gains only on pegs. Both effects must survive each draw.
                        if rule == "race":
                            sign = 1 if m == "phase" else -1
                            d = np.full(200, sign)
                        elif rule == "all" and task == plan.PEG:
                            d = np.ones(200, dtype=int)
                        else:
                            d = np.zeros(200, dtype=int)
                        rows.append(
                            {
                                "task": task,
                                "method": m,
                                "screen": side,
                                "repetition": i,
                                "rule": rule,
                                "delta": d,
                            }
                        )
    result = score.bootstrap(data, rows, draws=100)
    assert result["paired_95_pp"] == {"race": [0, 0], "all": [50, 50]}


def test_complete_frozen_plan_with_synthetic_scores_and_malformed_ledger(tmp_path):
    p = plan.derive()
    cases = [
        {**r, "scene": s, "steps": 1, "events": {}, "outcome": "success"}
        for r in p["schedule"]
        for s in p["panels"][r["task"]]
    ]
    n = len(cases)
    usage = {
        "episodes": n,
        "policies": 143,
        "requests": 0,
        "seal": {"count": n, "pending": None},
        "counts": {"episodes": n, "actions": n, "state_hashes": 2 * n, "native": n},
    }
    folder = tmp_path / "fake"
    score.export(folder, p, cases, usage)
    output = score.verify(folder, p)
    summary = output["estimates"]
    assert summary["overall"]["race"]["wins"] == 48000
    assert summary["overall"]["race"]["different"] == 21
    assert summary["omit_22_24"]["race"]["n"] == 44800
    assert summary["kits_primary"]["two"]["n"] == 12000
    assert output["methods"]["all"]["change"]["ties"] == 30
    assert output["bootstrap"]["paired_95_pp"]["race"] == [0, 0]
    assert len(output["highlighted"]) == 2
    with pytest.raises(ValueError, match="assignment"):
        score.coverage(p, [*cases[1:], cases[1]], usage)
    with pytest.raises(ValueError, match="accounting"):
        score.coverage(p, cases, {**usage, "requests": 1})
    path = folder / "decisions.csv"
    path.write_text(path.read_text().replace(",two,", ",maximum,", 1))
    with pytest.raises(ValueError, match="decisions"):
        score.verify(folder, p)


def test_one_favorable_program_is_one_half_of_one_jobs_effect():
    # One superior screening choice in just one phase archive. Other choices tie.
    rows = []
    for t in design.PRIMARY:
        for i in range(1, 31):
            for m in ("phase", "fresh"):
                for side in plan.SIDES:
                    for rule in plan.RULES:
                        positive = (t, i, m, side, rule) == (plan.PEG, 24, "phase", "Y", "race")
                        scores = np.full(plan.SITES, int(positive))
                        rows.append(
                            {
                                "task": t,
                                "method": m,
                                "screen": side,
                                "repetition": i,
                                "rule": rule,
                                "scores": scores,
                                "delta": scores,
                                "different": positive,
                                "missing": [],
                            }
                        )
    effect = score.group(rows)["race"]
    assert effect["wins"] == effect["gain"] == 200 and not effect["loss"]
    assert effect["minus_two"]["effect_pp"] == pytest.approx(100 / 240)
    assert effect["minus_two"]["wins"] == 1
    assert effect["minus_two"]["ties"] == 29
    assert effect["minus_two"]["leave_one_out_pp"][0] == 0
    assert score.method_differences(rows)["race"]["change"]["effect_pp"] == pytest.approx(100 / 120)
    assert score.group([r for r in rows if r["repetition"] not in (22, 24)])["race"]["wins"] == 0
