"""Check the cost, direction and information boundary of archive screening."""

from collections import Counter
from types import SimpleNamespace

import pytest

from benchmarks import splits
from evaluator.kits import KIT_COUNT, catalog
from report import race_eval, race_plan
from study import design


def group(n):
    return {
        "job": "x",
        "task": "peg",
        "method": "phase",
        "repetition": 1,
        "checkpoints": [2, 1],
        "priority": [{"slot": i, "policy": f"p{i}"} for i in range(1, n + 1)],
    }


@pytest.mark.parametrize("k", range(2, 11))
def test_exact_cost_and_initial_coverage_at_each_archive_size(k):
    for rule in race_eval.RULES[:-1]:
        access = []

        def outcome(s, i, access=access):
            assert 0 <= i < 20 and 1 <= s <= k
            access.append((s, i))
            return False

        winner, cost, ledger = race_eval.choose(group(k), rule, outcome)
        assert winner == 1
        assert cost == len(access) == (20 * k if rule == "all" else 40)
        assert access == [(x["slot"], i) for x in ledger for i in range(x["start"], x["end"])]
        assert len(set(access)) == len(access)
        if rule == "race":
            assert access[: 4 * k] == [(s, i) for s in range(1, k + 1) for i in range(4)]
            assert set(access[4 * k :]) == {(s, i) for s in (1, 2) for i in range(4, 24 - 2 * k)}


def test_repeat_leader_charged_twice_and_no_assessment_rule_is_deployable():
    g = group(3)
    g["checkpoints"] = [1, 1]
    winner, cost, spend = race_eval.choose(g, "two", lambda s, i: True)
    assert (winner, cost) == (1, 40)
    assert spend[0] == spend[1]
    with pytest.raises(ValueError, match="screening rule"):
        race_eval.choose(g, "maximum", lambda s, i: False)


def test_late_wins_cannot_revive_eliminated_program_and_final_ties_use_fixed_priority():
    g = group(3)

    def score(s, i):
        return i == 0 and s == 3 or i == 6 and s == 1 or i >= 4 and s == 2

    slot, cost, spend = race_eval.choose(g, "race", score)
    assert slot == 1 and cost == 40
    assert [s["slot"] for s in spend[3:]] == [3, 1]
    assert race_eval.choose(g, "all", score)[0] == 2
    assert race_eval.choose(g, "two", score)[0] == 2


def test_a_fold_does_not_use_assessment_scores_to_select():
    scenes = list(range(40))
    g = group(3)
    first = {
        ("peg", f"p{s}", i): "interrupted" if s == 2 else "truncated"
        for i in scenes
        for s in (1, 2, 3)
    }
    second = first | {("peg", "p3", i): "success" for i in range(20, 40)}
    summaries = []
    for data in (first, second):
        rows, choices = race_eval.outcomes(g, scenes, data)
        summaries.append({(x["screen"], x["rule"]): x for x in choices})
        assert rows[1]["wins"] == 0
    before, after = summaries
    for rule in race_eval.RULES[:-1]:
        for col in ("slot", "cost", "allocations"):
            assert before["X", rule][col] == after["X", rule][col]
    assert after["X", "maximum"]["assessment"] == after["X", "maximum"]["gain"] == 20
    assert after["Y", "race"]["slot"] == after["Y", "all"]["slot"] == 3
    assert after["Y", "race"]["assessment"] == 0
    with pytest.raises(ValueError, match="disjoint"):
        race_eval.outcomes(g, [0] * 40, second)


def test_plan_protects_main_ids_and_boards_and_balances_each_half():
    panels, boards = race_plan.panels()
    main = design.main_plan()["panels"]
    used = {s for task in main.values() for group in task.values() for s in group}
    assert len({s for seq in panels.values() for s in seq if s >= 128 and s not in used}) == 80
    original = {
        splits.kit_for_seed(s, KIT_COUNT) for seq in main[race_plan.KITS].values() for s in seq
    }
    development = {splits.kit_for_seed(i, KIT_COUNT) for i in range(128)}
    selected = {b["board"] for b in boards}
    assert len(selected) == 40 and not selected & original and len(selected - development) == 1
    assert [b["seed"] for b in boards] == panels[race_plan.KITS]
    items = catalog()
    for b in boards:
        assert b["board"] == splits.kit_for_seed(b["seed"], KIT_COUNT)
        assert b["shape"] == items[b["board"]]["obj_to_place"]
    for half in (boards[:20], boards[20:]):
        assert sorted(b["shape"] for b in half) == list(range(20))


def test_public_priority_includes_other_behaviors_and_rejected_slots_stay_out():
    job = SimpleNamespace(task=race_plan.KITS, key="kit", repetition=1, condition="fresh", slots=10)
    rows = [
        {
            "slot": i,
            "policy": f"p{i}",
            "behavior": str(i % 2),
            "successes": i // 4,
            "progress": float(i),
            "status": "evaluated" if i != 9 else "failed",
        }
        for i in range(1, 11)
    ]
    data = race_plan.archive(job, rows)
    assert data["checkpoints"] == [5, 10]
    assert [x["slot"] for x in data["priority"]] == [10, 5, 7, 1, 2, 3, 4, 6, 8]
    rows[0]["policy"] = "p10"
    with pytest.raises(ValueError, match="distinct"):
        race_plan.archive(job, rows)


def test_summary_averages_a_pair_of_folds_and_preserves_every_matched_repetition():
    data = []
    for task in design.PRIMARY:
        for method in ("phase", "fresh"):
            for r in range(1, 31):
                row = {
                    "task": task,
                    "method": method,
                    "repetition": r,
                    "programs": 5,
                    "best_wins": 8,
                }
                for rule in race_eval.RULES:
                    gain = int(
                        rule == "race" and r == 1 and task == race_plan.PEG and method == "fresh"
                    )
                    for metric, v in zip(
                        ("gain", "loss", "assessment", "different", "cost"),
                        (gain, 0, gain, gain, 80),
                        strict=True,
                    ):
                        row[f"{rule}_{metric}"] = v
                data.append(row)
    summary = race_eval.summarize(data)
    overall = summary["overall"]
    assert overall["race"]["minus_two"]["blocks_pp"] == [0.625] + [0] * 29
    assert overall["race"]["minus_two"]["effect_pp"] == pytest.approx(100 / (120 * 40))
    assert overall["at_least_eight"] == 120 and overall["best_counts"] == {"8": 120}
    assert Counter(row["task"] for row in data) == dict.fromkeys(design.PRIMARY, 60)
    with pytest.raises(ValueError, match="Incomplete"):
        race_eval.summarize(data[:-1])
