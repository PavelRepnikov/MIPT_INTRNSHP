"""Audit the post-publication readers using public releases and small counterexamples."""

import csv
import json
from collections import Counter
from copy import deepcopy
from fractions import Fraction

import pytest

from quartet.verification import reset_audit as reset
from quartet.verification import verify_raw as raw


def table(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_restore_clocks_and_keep_effective_observations_in_behavior_hash():
    original = {
        "episode": {
            "task": raw.TASK,
            "seed": 5,
            "actions": [[1]],
            "state_hashes": ["a", "b"],
            "reset_sensor_hash": "s",
            "outcome": "success",
            "elapsed_s": 1,
            "policy_s": 0.1,
        },
        "capture": 10,
        "cost": {"geometry_s": 2},
        "policy": "p",
        "success": True,
    }
    repeat = deepcopy(original)
    repeat["episode"].update(elapsed_s=3, policy_s=0.3)
    repeat.update(capture=20, cost={"geometry_s": 4})
    delta = {
        "digest": raw.digest(repeat),
        "capture": 20,
        "clock": {"elapsed_s": 3, "policy_s": 0.3},
        "geometry_s": 4,
    }
    assert raw.expand(original, delta) == repeat
    assert raw.trial(original, "p", 5) == raw.trial(repeat, "p", 5)
    for field in ("reset_sensor_hash", "actions", "state_hashes"):
        changed = deepcopy(repeat)
        changed["episode"][field] = "changed"
        assert raw.behavior(original) != raw.behavior(changed)
    with pytest.raises(ValueError, match="reconstructed rerun"):
        raw.expand(original, dict(delta, capture=1))
    with pytest.raises(ValueError, match="timing update"):
        raw.expand(original, dict(delta, clock={**delta["clock"], "actions": []}))
    with pytest.raises(ValueError, match="binary result"):
        raw.trial(dict(repeat, success=False), "p", 5)


def test_one_changed_rerun_can_affect_two_branches_and_pending_is_separate():
    original = ("a", "program", "success", 3, "first")
    obs = {"j1": original, "j2": original, "j3": ("b", "other", "success", 2, "second")}
    after = {"a": ("truncated", 4, "new"), "b": (None, 0, None)}
    stats = {
        "comparisons": 3,
        "executions_reserved": 2,
        "executions_completed": 1,
        "actions": 4,
        "native_changed": 2,
        "unique_native_changed": 1,
        "original_only_wins": 2,
        "repeat_only_wins": 0,
        "classifications": {"changed": 2, "missing": 1},
    }
    assert raw.replay_totals(obs, after, stats) == (0, 2)
    with pytest.raises(ValueError, match="replay counts"):
        raw.replay_totals(obs, after, dict(stats, unique_native_changed=2))
    with pytest.raises(ValueError, match="behavioral matches"):
        raw.replay_totals(obs, after, dict(stats, classifications={"exact": 3}))


@pytest.fixture
def decisions():
    plan = raw.load("registration.json")["plan"]["groups"]
    runs = table(raw.DATA / "results/runs.csv")
    scores = {r["job"]: int(r["score"]) for r in runs}
    return plan, scores, raw.load("allocation.json"), raw.load("selection.json")


@pytest.mark.parametrize("change", ["weight", "score", "unit"])
def test_changed_validation_record_fails(decisions, change):
    _, scores, _, selection = decisions
    group = selection["groups"][0]
    if change == "weight":
        units = group["methods"]["matched"]["deployed"]
        units[0] += 1
        units[1] -= 1
    elif change == "score":
        scores[group["jobs"][0]] += 1
    else:
        selection["unit_denominator"] += 1
    with pytest.raises(ValueError, match="selection weights|validation ranks|weight unit"):
        raw.weights(*decisions)


def test_recompute_paired_estimates_and_detect_interval_change(decisions):
    laws = raw.weights(*decisions)
    assert all(sum(d.values()) == 1 for d in laws.values())
    selection = decisions[-1]
    for g in selection["groups"]:
        assert all(sum(d[j] for j in g["jobs"]) == Fraction(1, 12) for d in laws.values())
    wins = {r["job"]: int(r["wins"]) for r in table(raw.DATA / "results/runs.csv")}
    values = raw.endpoint(wins, laws, 86)
    assert values["primary_pp"] == pytest.approx(-0.13727390181)
    assert values["secondary_pp"] == pytest.approx(0.21802325581)
    summary = json.loads((raw.DATA / "results/summary.json").read_bytes())
    raw.published_effects(laws, wins, selection, summary)
    summary["contrasts"]["primary"]["student_95_pp"][1] += 0.001
    with pytest.raises(ValueError, match="nominal interval"):
        raw.published_effects(laws, wins, selection, summary)


def test_only_actual_slot_and_selected_checkpoint_included():
    key = f"{raw.TASK}/17/wrist"
    chosen = {key: {"slot": 3, "checkpoint": 10}}
    assert reset.location("search", f"search/{key}/slots/0003/program.py", chosen) == key
    assert reset.location("search", f"search/{key}/slots/0001/program.py", chosen) is None
    assert reset.location("validation", f"validation/{key}/5/9.json", chosen) is None
    assert reset.location("validation", f"validation/{key}/10/9.json", chosen) == key
    assert reset.location("test", f"test/{key}/9.json", chosen) == key


def test_repeated_controllers_must_agree_before_collapsing():
    jobs = {"a": {"policy": "p"}, "b": {"policy": "p"}}
    event = ("policy_error", {"exception": "TypeError", "line": 2})
    assert reset.distinct_counts(jobs, dict.fromkeys(jobs, event)) == {"policy_error": 1}
    with pytest.raises(ValueError, match="repeated program"):
        reset.distinct_counts(jobs, {"a": event, "b": ("truncated", {})})
    with pytest.raises(ValueError, match="selected outcomes"):
        reset.distinct_counts(jobs, {"a": event})


def test_public_comparisons_and_layout_totals_agree():
    rows = table(raw.HERE / "results/comparisons.csv")
    outcomes = Counter(r["before"] for r in rows)
    assert outcomes == {"policy_error": 63, "truncated": 8163, "success": 30}
    first = [r for r in rows if r["first"] == "True"]
    assert len({r["key"] for r in first}) == len(first) == 7396
    assert all(r["classification"] == "exact" and r["before"] == r["after"] for r in rows)
    assert sum(r["before"] == "success" for r in first) == 26
    assert len({r["policy"] for r in first if r["before"] == "success"}) == 11
    layouts = table(reset.FOLDER / "layouts.csv")
    assert len({r["scene"] for r in layouts}) == len(layouts) == 114
    assert all(r["peg"] == r["face"] == "1" for r in layouts)
    test = {r["scene"]: r for r in layouts if r["stage"] == "test"}
    assert len(test) == 86
    assert sum(r["target"] == "0" for r in test.values()) == 21
    for sample, prefix in ((first, "distinct_"), (rows, "")):
        for name, end in (("errors", "policy_error"), ("wins", "success")):
            counts = Counter(r["scene"] for r in sample if r["before"] == end)
            assert all(int(r[prefix + name]) == counts[scene] for scene, r in test.items())
    assert all((r["target"] == "0") == (int(r["errors"]) > 0) for r in test.values())
    assert all(r["wins"] == "0" for r in test.values() if r["target"] == "0")


def test_recompute_omissions_and_deployment_from_released_exceptions():
    selection = raw.load("selection.json")
    panels = raw.load("registration.json")["plan"]["panels"][raw.TASK]
    layouts = table(reset.FOLDER / "layouts.csv")
    for row in layouts:
        for key in ("errors", "wins", "distinct_errors", "distinct_wins", "target", "square"):
            row[key] = int(row[key])
    errors = table(reset.FOLDER / "exceptions.csv")
    for row in errors:
        row["scene"] = int(row["scene"])
    measured = reset.analysis(selection, panels, layouts, errors)
    published = json.loads((reset.FOLDER / "summary.json").read_bytes())
    for key, value in json.loads(json.dumps(measured)).items():
        assert value == published[key]
    assert measured["same_class_and_line"] == 6
    omissions = measured["omit_one_validation_layout"]
    assert [r["omitted_scene"] for r in omissions if r["seen_again"] < 6] == [1111263600]
    assert Counter(r["seen_again"] for r in omissions) == {1: 1, 6: 19}
    assert measured["deployment_error_percent"] == pytest.approx(
        {"rule": 1.06589147, "matched": 1.25968992, "fresh": 0.62984496}
    )
