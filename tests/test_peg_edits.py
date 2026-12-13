"""Prespecified branch predictions, exhaustive sibling coverage and matched trials."""

import json
from collections import Counter

import pytest

from benchmarks import fixed_panel, peg_edits
from evaluator import simulator as sim
from search import logs, numeric, program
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
