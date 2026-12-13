"""Numerical peg searches use the normal archive, edit permissions and accounting."""

import csv
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import audit, comparison, config, records, report, runner
from search import logs, numeric, program, variation
from search.repair import rules, tracking
from tests.test_repair import trial
from tests.test_search import Scene, mock_search

DIRECTORY = Path(config.__file__).parent / "configs"


def design(start="forward"):
    return json.loads((DIRECTORY / f"peg-{start}.json").read_text())


@pytest.mark.parametrize("start", ["forward", "short"])
def test_local_cost_and_restrictions(start, monkeypatch):
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("unexpected provider access"))
    plan, tapes = config.read(DIRECTORY / f"peg-{start}.json")
    assert not tapes and not plan.live and not plan.recorded
    assert {job.method for job in plan.jobs} == {"phase", "clearance", "random"}
    assert all(j.config.peg_start == start and j.config.placement_entry for j in plan.jobs)
    assert plan.budget == {
        "searches": 15,
        "proposals": 90,
        "episode_slots": {"search": 720, "validation": 180, "research": 120},
        "episodes": 1020,
        "live_calls": 0,
        "completion_tokens": 0,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "live"},
        {"peg_start": "other"},
        {"peg_start": None},
        {"founders": 2},
        {"slots": 10, "checkpoints": [10]},
        {"methods": ["fixed", "housing"], "baseline": "fixed"},
    ],
)
def test_no_mixed_or_overfull_search(change):
    with pytest.raises(ValueError, match="peg start|Numeric peg"):
        config.build({**design(), **change})


def test_start_programs_and_locked_functions():
    original = program.validate(variation.proposal("fixed", 5)[1]["source"])
    forward = numeric.proposal(numeric.STARTS["forward"])
    source = program.validate(forward["source"]).source
    assert original.source == source
    assert sandbox.identifier(source) == (
        "candidate:59400571d2a204a1238f5c2e8dc6ff82041cc0c6459523019418f710baf87df3"
    )
    short = program.validate(numeric.proposal(numeric.STARTS["short"])["source"], anchor=source)
    assert short.changed == ["grasp", "place"]
    for phase in numeric.VALUES:
        altered = {**numeric.DEFAULTS, phase: numeric.VALUES[phase][-1]}
        child = numeric.proposal(altered)
        assert program.validate(child["source"], anchor=source, allowed=phase).changed == [phase]
        assert child["input_tokens"] == child["output_tokens"] == 0
        with pytest.raises(ValueError, match="setting"):
            numeric.proposal({**altered, phase: False})
    with pytest.raises(ValueError, match="one numeric"):
        numeric.proposal({"grasp": 0.4})


@pytest.mark.parametrize("phase", [*numeric.VALUES, None])
def test_one_parameter_per_mutation_no_replacement(phase):
    cfg = SimpleNamespace(peg_start="short", seed=19)
    history = [{"parameters": numeric.parameters(cfg, [], None)}]
    for _ in range(numeric.SLOTS - 1):
        parent = history[0]["parameters"]
        edit = {"allowed": phase, "anchor": 1}
        candidate = numeric.parameters(cfg, history, edit)
        assert candidate == numeric.parameters(cfg, history, edit)
        assert {"parameters": candidate} not in history
        changed = [p for p in parent if parent[p] != candidate[p]]
        assert len(changed) == 1 and (phase is None or changed == [phase])
        history.append({"parameters": candidate})


@pytest.mark.parametrize("name", ["forward", "adaptive-short"])
def test_local_search_pause_resume_matched_edits_and_replay(tmp_path, monkeypatch, name):
    mock_search(monkeypatch)
    monkeypatch.setattr(Scene.spec, "id", sim.PEG)
    monkeypatch.setattr(sim, "layout_hash", sim.state_hash)
    monkeypatch.setattr(sim, "milestones", lambda *_: {})

    def forbidden(*args):
        pytest.fail("Local mutation tried to request a model response")

    def finish(observer, outcome, monitor):
        assert observer.camera and observer.entry
        return trial(0)["feedback"]["diagnosis"], {"geometry_s": 0.01, "ik_calls": 14}

    monkeypatch.setattr(tracking.Diagnosis, "finish", finish)
    monkeypatch.setattr(deepseek, "token", forbidden)
    monkeypatch.setattr(deepseek, "complete", forbidden)
    spec = design(name)
    spec.update(seeds=[17], slots=3, checkpoints=[1, 3])
    spec["tasks"][sim.PEG].update(search=[0, 1], validation=[2], research=[3])
    path = tmp_path / "study.json"
    path.write_text(json.dumps(spec))
    root = tmp_path / "study"
    with pytest.raises(ValueError, match="--live"):
        runner.start(path, root, live=True)
    _, paused = runner.start(path, root, stop_after=2)
    assert paused is None
    result = runner.advance(root)
    manifest, verified = records.results(root)
    assert result == verified and manifest["model"] == numeric.OPERATOR
    assert result["usage"]["search_calls"] == 18
    assert audit.audit(root)["episodes"] == 27
    assert result["usage"]["live_calls"] == result["usage"]["invalid"] == 0
    assert len({j["founders"][0] for j in result["jobs"]}) == 1
    for job in result["jobs"]:
        folder = root / "searches" / job["key"]
        assert logs.read(folder / "manifest.json")["model"] == numeric.OPERATOR
        rows = job["lineage"]
        assert len(rows) == 3 and rows[0]["parent"] is None
        for row in rows[1:]:
            assert row["changed"] == row["allowed"]
            if job["method"] != "random":
                assert row["changed"] == ("place" if job["method"] == "phase" else "grasp")
    report.render(root)
    assert len(list(csv.DictReader((root / "lineage.csv").read_text().splitlines()))) == 9
    assert "best search success" in (root / f"{sim.PEG}.svg").read_text()
    assert "Numerical search" in (root / "report.md").read_text()
    other, repeated = runner.start(root / "replay.json", tmp_path / "reproduced")
    report.render(other)
    assert result["outcomes"] == repeated["outcomes"]
    assert audit.audit(other) == audit.audit(root)
    assert (root / "lineage.csv").read_bytes() == (other / "lineage.csv").read_bytes()
    assert (root / "search.csv").read_bytes() == (other / "search.csv").read_bytes()
    assert all(r["same_founders"] for r in comparison.compare(root, other)["rows"])
    plan, tapes = config.read(root / "replay.json")
    tapes[plan.jobs[0].key]["turns"][0]["generation"]["source"] = "changed"
    with pytest.raises(ValueError, match="numeric settings"):
        config.check_tapes(plan, tapes)


@pytest.mark.parametrize("start", ["forward", "short"])
def test_adaptive_condition_has_its_own_offline_budget(start):
    spec = design("adaptive-" + start)
    plan = config.build(spec)
    assert not plan.live and not plan.recorded
    assert {j.method for j in plan.jobs} == {"random", "clearance", "adaptive"}
    assert len(plan.jobs) == 24 and plan.budget["episodes"] == 1632
    assert plan.budget["live_calls"] == 0 and plan.budget["completion_tokens"] == 0
    assert set(spec["seeds"]).isdisjoint(design(start)["seeds"])
    panels = spec["tasks"][sim.PEG]
    assert set(panels["research"]).isdisjoint(range(44, 60))
    cfg = next(j.config for j in plan.jobs if j.method == "adaptive")
    with pytest.raises(ValueError, match="Unknown repair condition"):
        replace(cfg, peg_start=None)
    with pytest.raises(ValueError, match="offline"):
        config.build({**spec, "mode": "live"})


def test_adaptive_draw_depends_on_this_parent_not_previous_success_or_flag():
    job = next(j for j in config.build(design("adaptive-short")).jobs if j.method == "adaptive")
    for p, expected in [(0, "place"), (1, "grasp")]:
        cfg = replace(job.config, redirect_probability=p)
        for flag in (True, False):
            evidence = {"phase": "place", "redirect": flag}
            assert rules.allowed(cfg, evidence, 2, parent_successes=1) == expected
            assert rules.allowed(cfg, evidence, 3, parent_successes=0) == (
                "grasp" if flag else "place"
            )
        assert rules.allowed(cfg, {"phase": "transport"}, 4, parent_successes=2) == "transport"
        with pytest.raises(ValueError, match="successes"):
            rules.allowed(cfg, evidence, 2)
        assert rules.random_draw(cfg, 6) == rules.random_draw(replace(cfg, condition="random"), 6)
