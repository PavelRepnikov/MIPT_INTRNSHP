"""Cross-check sparse cue observations and the independent scoring path."""

import json

import pytest

from evaluator import simulator as sim
from report import check_cues, cue_eval, cue_plan, cue_replay, diagnostics
from search import logs
from study import design


def test_signal_recovery_uses_first_pair_for_the_same_grip():
    sample = {
        "monitor": {"events": {"lift": 36}},
        "checks": [[8, 1, True], [13, 3, False], [21, 3, False], [26, 3, False], [31, 3, True]],
        "strict": None,
    }
    assert check_cues.first_signals(sample) == {
        "tentative": 26,
        "strict": None,
        "lift": 36,
        "shaft": 31,
        "carry": None,
    }


def test_empty_stream_and_repeated_assignment_reconstruct_accuracy(tmp_path, monkeypatch):
    empty = {"seed": 7, "outcome": "policy_error", "actions": [], "milestones": {}}
    saved = {"policy": "example", "monitor": {"events": {}}, "episode": empty}
    path = tmp_path / "source.json"
    logs.write(path, saved)
    plan = {"study": "dry"}
    file = tmp_path / "plan.json"
    logs.write(file, plan)
    monkeypatch.setattr(cue_plan, "PLAN", file)
    groups = {"x": [("A", 1, path), ("B", 1, path)]}
    sample = {
        "identity": {"plan": logs.digest(plan), "streams": logs.digest(["x"])},
        "timer": {"running": False, "active_s": 0.2},
        "samples": {
            "x": {
                "key": "x",
                "monitor": saved["monitor"],
                "strict": None,
                "checks": [],
                "diagnosis": None,
                "positive": [],
                "seconds": 0.1,
            }
        },
    }
    monkeypatch.setattr(cue_replay, "collect", lambda *a: sample)
    directory = tmp_path / "output"
    cue_replay.audit(groups, tmp_path, tmp_path / "cache", directory)
    table = {
        (s, 1, 7): {"outcome": "policy_error", "steps": "0", "events": "{}", "policy": "example"}
        for s in ("A", "B")
    }
    rows, counts = check_cues.accuracy(directory, table, plan)
    assert len(rows) == 2 and len(counts) == 20
    assert [r["n"] for r in counts if r["cue"] == "tentative"] == ["1", "0", "2", "0"]
    table["A", 1, 7]["events"] = json.dumps({"frame_lifted": 1})
    with pytest.raises(ValueError, match="labels"):
        check_cues.accuracy(directory, table, plan)


def test_paired_fresh_results_match_an_independent_tabulation_and_reject_a_changed_selection(
    tmp_path,
):
    candidates = [
        {"slot": 1, "policy": "a", "successes": 0, "progress": 99},
        {"slot": 2, "policy": "b", "successes": 0, "progress": 80},
    ]
    groups = [
        {
            "job": f"{rep}/{m}",
            "method": m,
            "repetition": rep,
            "candidates": candidates,
            "original": 1,
        }
        for rep in range(1, 6)
        for m in design.METHODS
    ]
    panel = list(range(20))
    plan = {
        "study": "sample",
        "groups": groups,
        "panels": {sim.TOOLHANG: panel},
        "schedule": candidates,
        "episodes": 40,
    }
    pairs = []
    for group in groups:
        signal = group["repetition"] == 2
        selected = check_cues.ranking(
            group, [{"slot": "2", "tentative": "32", "valid": str(signal)}]
        )
        assert selected == cue_eval.leaders(group, {1: 0, 2: int(signal)})
        pairs.append(selected)
    trials = [
        {
            "policy": p,
            "scene": s,
            "outcome": "truncated",
            "events": {"frame_lifted": 8} if p == "b" and s < 3 else {},
        }
        for p in "ab"
        for s in panel
    ]
    programs, results = cue_eval.compare(plan, pairs, trials)
    usage = {"episodes": 40, "requests": 0, "counts": {"episodes": 40}}
    diagnostics._json(
        tmp_path / "summary.json",
        {"study": plan["study"], "usage": usage, "leaders": cue_eval.summarize(results)},
    )
    diagnostics._csv(tmp_path / "programs.csv", programs)
    diagnostics._csv(tmp_path / "leaders.csv", results)
    table = [{**r, "events": json.dumps(r["events"])} for r in trials]
    result = check_cues.panel_checks(tmp_path, plan, pairs, table)
    assert result["leaders"]["lift"]["effect_pp"] == 3
    assert result["leaders"]["changed"] == 5
    pairs[0]["alternative"]["slot"] = 2
    with pytest.raises(ValueError, match="paired program"):
        check_cues.panel_checks(tmp_path, plan, pairs, table)
