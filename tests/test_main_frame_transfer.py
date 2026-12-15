"""Prediction quality uses only post-collection evidence. No new scores."""

from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from report import frame_transfer as transfer


def test_repeated_program_first_fault_and_missing_scene(monkeypatch):
    task = sim.PROCEDURAL
    a, b = "job1", "job2"
    ordered_jobs = [SimpleNamespace(task=task, key=job) for job in (a, b)]
    monkeypatch.setattr(transfer.design, "jobs", lambda plan: ordered_jobs)
    plan = {"panels": {task: {"test": [1, 2, 3]}}}
    selected = {job: {"policy": "source"} for job in (a, b)}
    frames = [
        {
            "policy": "source",
            "frame": seed,
            "job": task + "/100/phase",
            "outcome": "policy_error" if seed == 5 else "valid",
            "exception": "TypeError",
            "line": 2,
        }
        for seed in [0, 1, 5]
    ]
    faults, panels = [], []
    for key in (a, b):
        for scene, outcome in [("1", "policy_error"), ("2", "interrupted"), ("3", "success")]:
            record = {
                "job": key,
                "scene": scene,
                "outcome": outcome,
                "steps": "3" if key == a and scene == "1" else "0",
            }
            panels.append({**record, "panel": "test", "policy": "source"})
            if scene != "3":
                faults.append({**record, "stage": "test", "exception": "TypeError", "line": "2"})
    rows = list(transfer.join(frames, panels, faults, selected, plan))
    assert len(rows) == 4
    first = [r for r in rows if r["rule"] == "first_two"]
    assert transfer.summarize(first, False)["warn"] == 0
    mixed = [r for r in rows if r["rule"] == "missing_target"]
    jobs = transfer.summarize(mixed, False)
    assert jobs["warn_with_first_error"] == jobs["same_site"] == jobs["later_episodes"] == 1
    assert jobs["warn_without_first_error"] == 1
    assert jobs["missing_episodes"] == jobs["warn_wins_episodes"] == 2
    sources = transfer.summarize(mixed, True)
    assert sources["first_error"] == 0 and sources["warn_wins_episodes"] == 1
    with pytest.raises(ValueError, match="Different test"):
        list(transfer.join(frames, panels[:-1], faults, selected, plan))
    with pytest.raises(ValueError, match="Repeated probe"):
        list(transfer.join(frames + frames, panels, faults, selected, plan))
    with pytest.raises(ValueError, match="Mismatched fault"):
        list(transfer.join(frames, panels, [{**r, "steps": "2"} for r in faults], selected, plan))


def test_site_needs_specific_line():
    assert transfer.site({"exception": "CandidateExited", "line": None}) is None
    assert transfer.site({"exception": "KeyError", "line": "11"}) == ("KeyError", 11)
