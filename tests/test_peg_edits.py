"""Prespecified branch predictions, exhaustive sibling coverage and matched trials."""

import json
from collections import Counter

import pytest

from benchmarks import fixed_panel, peg_edits
from evaluator import simulator as sim
from search import evaluation, logs, numeric, program
from tests.test_repair import trial
from tests.test_search import mock_search, source


def _evidence(choices):
    trials = []
    layouts = [0, 1, 2, 3, 17, 23, 42, 43]
    for scene, choice in zip(layouts, choices, strict=True):
        t = trial(scene, result="redirect" if choice is not None else "not_blocked")
        t["feedback"]["diagnosis"]["clearance"]["alternatives"] = [
            {"pinch": True, "reachable": i == choice} for i in range(3)
        ]
        trials.append(t)
    return trials


def test_recommend_only_reachable_when_eligible():
    rows = _evidence([2, 1, 2, 1, 2, 1, None, None])
    choice = numeric.recommend(numeric.DEFAULTS, rows)
    assert choice == {
        "phase": "place",
        "permission": "grasp",
        "votes": 6,
        "placement_failures": 8,
        "certified": {"0.75": 3, "0.6": 3},
        "value": 0.6,
    }
    rows[1]["feedback"]["diagnosis"]["stable"] = False
    assert numeric.recommend(numeric.DEFAULTS, rows)["value"] == 0.75
    rows[0]["feedback"]["outcome"] = "success"
    rows[2]["feedback"]["outcome"] = "success"
    assert numeric.recommend(numeric.DEFAULTS, rows)["value"] is None
    assert numeric.recommend(numeric.STARTS["short"], rows)["value"] == 0
    assert (
        numeric.recommend(numeric.DEFAULTS, [trial(0, "grasp"), trial(1, "grasp")])["value"] is None
    )


def test_exhaustive_menu_and_score_all_children():
    evidence = {
        "forward": _evidence([2] * 5 + [None] * 3),
        "short": _evidence([None] * 8),
    }
    plan, programs = peg_edits._prepare(peg_edits.design(), evidence)
    assert list(programs) == plan["order"] and list(programs) != list(plan["menu"])
    assert len(programs) == 34 and len(set(programs.values())) == 32
    assert plan["episode_cap"] == 272
    assert Counter(entry["phase"] for entry in plan["menu"].values()) == {
        "grasp": 16,
        "place": 16,
        None: 2,
    }
    expected = {"forward": ("grasp", 0.75), "short": ("place", 0.0)}
    cells = {}
    for key, entry in plan["menu"].items():
        start = key.split("/")[0]
        decision = plan["predictions"][start]
        phase, value = expected[start]
        assert decision["permission"] == phase
        assert plan["menu"][decision["program"]]["value"] == value
        if entry["phase"] is None:
            solved = [52]
        elif entry["phase"] == phase:
            solved = [52, 53]
        else:
            solved = []
        cells[key] = {"solved": solved}
    result = peg_edits.contrasts(plan, cells)
    assert result["difference"] == 0.5
    assert result["forward"]["grasp"]["recovered"] == 8
    assert result["short"]["grasp"]["lost"] == 8
    assert result["short"]["prespecified"]["above_mean"] == 0
    assert result["one_edit"] == {
        "phase": 0.125,
        "clearance": 0.25,
        "random": 0.125,
        "always_grasp": 0.125,
    }
    plan["predictions"]["short"]["phase"] = "transport"
    assert peg_edits.contrasts(plan, cells)["one_edit"] is None
    del cells["forward/grasp/0"]
    with pytest.raises(ValueError, match="eight"):
        peg_edits.contrasts(plan, cells)


def test_scoring_panel_rejects_overlap_and_changed_grid(tmp_path, monkeypatch):
    original = peg_edits.design()
    path = tmp_path / "design.json"
    monkeypatch.setattr(peg_edits, "DESIGN", path)
    for change in (
        {"parameter_space": "changed"},
        {"development_scenes": list(range(48, 56))},
        {"development_scenes": list(range(120, 128)) + [128]},
        {"model_calls": 1},
        {"episode_cap": 271},
    ):
        path.write_text(json.dumps({**original, **change}))
        with pytest.raises(ValueError):
            peg_edits.design()


def test_shared_runner_seals_trials_checks_copies_and_never_reruns(tmp_path, monkeypatch):
    calls, _ = mock_search(monkeypatch)
    root = tmp_path / "panel"
    spec = {
        "development_scenes": [0, 1],
        "task": sim.WARMUPS[0],
        "episode_cap": 4,
        "model_calls": 0,
    }
    raw = program.validate(source()).source
    programs = {"a/1": raw, "b/2": raw}

    def run(resume=False):
        return fixed_panel.run(
            root, spec, programs, lambda cells: {}, implementation=__file__, resume=resume
        )

    result = run()
    assert not calls and result["cells"]["a/1"] == result["cells"]["b/2"]
    monkeypatch.setattr(sim, "make_env", lambda *_: pytest.fail("unexpected simulation"))
    assert run(resume=True) == result
    bad = root / "a/1/1.json"
    log = logs.read(bad)
    log["success"] = True
    logs.write(bad, log)
    with pytest.raises(ValueError, match="trials changed"):
        run(resume=True)


def test_fixed_panel_pause_counts_absolute_slots_and_never_repeats(tmp_path, monkeypatch):
    mock_search(monkeypatch)
    root = tmp_path / "panel"
    raw = program.validate(source()).source
    programs = {"first": raw, "second": raw}
    spec = {
        "development_scenes": [0, 1, 2],
        "task": sim.WARMUPS[0],
        "episode_cap": 6,
        "model_calls": 0,
    }
    evaluated = []
    evaluate = evaluation.evaluate

    def observe(env, candidate, seed, **kwargs):
        evaluated.append(seed)
        return evaluate(env, candidate, seed, **kwargs)

    monkeypatch.setattr(evaluation, "evaluate", observe)

    def run(limit=None):
        return fixed_panel.run(
            root,
            spec,
            programs,
            lambda rows: {"complete": len(rows)},
            implementation=__file__,
            resume=root.exists(),
            stop_after=limit,
        )

    for bad in [0, -1, True, 1.5, 7]:
        with pytest.raises(ValueError, match="stop-after"):
            run(bad)
        assert not root.exists()
    for limit in [1, 3, 4, 4]:
        assert run(limit) == {"paused": True, "charged": limit, "episode_cap": 6}
        assert evaluated == (spec["development_scenes"] * 2)[:limit]
        assert not (root / "results.json").exists()
        timing = logs.read(root / "timing.json")
        assert not timing["running"] and not timing["partial"]
    with pytest.raises(ValueError, match="already charged"):
        run(2)
    assert run()["contrasts"] == {"complete": 2}
    assert run(6) == logs.read(root / "results.json")["results"]
    assert evaluated == spec["development_scenes"] * 2
    assert not logs.read(root / "results.json")["partial_time"]


@pytest.mark.parametrize("interruptions", [{1}, {0, 1, 2}])
def test_resume_charge_missing_and_finish_all_remaining(tmp_path, monkeypatch, interruptions):
    mock_search(monkeypatch)
    root = tmp_path / "panel"
    scenes = [0, 1, 2]
    spec = {
        "development_scenes": scenes,
        "task": sim.WARMUPS[0],
        "episode_cap": 6,
        "model_calls": 0,
    }
    raw = program.validate(source()).source
    programs = {"left": raw, "right": raw}
    attempts = []
    evaluate = evaluation.evaluate

    def stop(env, candidate, seed, **kwargs):
        attempts.append(seed)
        if seed in interruptions and attempts.count(seed) == 1:
            raise RuntimeError("interruption")
        return evaluate(env, candidate, seed, **kwargs)

    def contrasts(cells):
        return {"left": len(cells["left"]["solved"]) / len(scenes)}

    monkeypatch.setattr(evaluation, "evaluate", stop)

    def run(resume=False, keep=False):
        return fixed_panel.run(
            root,
            spec,
            programs,
            contrasts,
            implementation=__file__,
            resume=resume,
            keep_missing=keep,
        )

    with pytest.raises(ValueError, match="requires"):
        run(keep=True)
    with pytest.raises(RuntimeError, match="interruption"):
        run()
    # Simulate the checkpoint left behind after an abrupt process loss.
    path = root / "timing.json"
    logs.write(path, {**logs.read(path), "running": True})
    for i in range(len(interruptions)):
        before = list(attempts)
        with pytest.raises(ValueError, match="Interrupted attempt"):
            run(True)
        assert attempts == before
        if i < len(interruptions) - 1:
            with pytest.raises(RuntimeError, match="interruption"):
                run(True, True)
    result = run(True, True)
    assert attempts == scenes * 2
    assert result["contrasts"] is None
    status = result["incomplete"]
    assert status["completed"] == 6 - len(interruptions)
    assert status["charged"] == 6 and logs.read(root / "results.json")["partial_time"]
    assert [r["scene"] for r in status["missing"]] == sorted(interruptions)
    for seed in interruptions:
        assert not (root / "left" / f"{seed}.json").exists()
        assert (root / "right" / f"{seed}.json").exists()
    if len(interruptions) == 1:
        assert status["as_success"]["left"] - status["as_failure"]["left"] == pytest.approx(1 / 3)
    else:
        assert "as_success" not in status and "as_failure" not in status
    assert run(True) == result and attempts == scenes * 2
    logs.write(root / "left" / "missing.json", {"scenes": []})
    with pytest.raises(ValueError, match="trials changed"):
        run(True)
