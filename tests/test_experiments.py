"""Manager regressions. Real isolated workers and journal files, fake simulator and model."""

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from benchmarks import deepseek, splits
from evaluator import simulator as sim
from experiments import analysis, audit, comparison, config, parents, records, report, runner
from experiments.__main__ import dispatch, parser
from search import evaluation, logs, population
from search.repair import rules, tracking
from tests.test_repair import change, trial
from tests.test_search import PHASES, Scene, mock_search, source

TASK = sim.WARMUPS[0]
EXAMPLES = Path(config.__file__).parent / "configs"


def spec(**changes):
    return {
        "schema": 1,
        "id": "test-run",
        "mode": "live",
        "hypothesis": "test hypothesis",
        "motivation": "a test",
        "methods": ["phase"],
        "baseline": "phase",
        "tasks": {TASK: {"search": [0, 1], "validation": [3], "research": [4]}},
        "seeds": [11],
        "slots": 2,
        "founders": 1,
        "checkpoints": [1, 2],
        "max_tokens": 64,
        "budget": {"episodes": 1000, "live_calls": 100, "completion_tokens": 6400},
        **changes,
    }


def save(root, data):
    path = root / "study.json"
    path.write_text(json.dumps(data))
    return path


def cli(*args):
    dispatch(parser().parse_args([str(a) for a in args]))


@pytest.fixture
def local(monkeypatch):
    def finish(self, outcome, monitor):
        diagnosis = trial(0)["feedback"]["diagnosis"]
        if outcome == "success":
            diagnosis = {
                "object": "peg",
                "first": None,
                "reached": list(PHASES),
                "reason": "success",
            }
        return diagnosis, {"geometry_s": 0.01, "ik_calls": 14}

    monkeypatch.setattr(tracking.Diagnosis, "finish", finish)
    return mock_search(monkeypatch)


@pytest.mark.parametrize(
    ("name", "episodes", "calls"),
    [
        ("stack-replay", 60, 0),
        ("peg-replay", 108, 0),
        ("peg-quick", 276, 30),
        ("peg-camera", 276, 30),
        ("peg-entry", 276, 30),
        ("peg-mechanism", 2208, 240),
        ("peg-collection", 368, 40),
        ("peg-small", 1080, 114),
        ("peg-medium", 3072, 342),
        ("full-development", 25440, 2910),
    ],
)
def test_examples_plan_with_no_models_or_simulation(name, episodes, calls, monkeypatch):
    monkeypatch.setattr(sim, "make_env", lambda *_: pytest.fail("unexpected simulation"))
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("unexpected key lookup"))
    plan, tapes = config.read(EXAMPLES / (name + ".json"))
    assert plan.budget["episodes"] == episodes and plan.budget["live_calls"] == calls
    assert bool(tapes) == (not calls)
    assert plan.summary() == config.build(plan.spec).summary()


@pytest.mark.parametrize(
    "changes",
    [
        {"schema": True},
        {"id": "../unsafe"},
        {"mode": "automatic"},
        {"seeds": [True]},
        {"seeds": [1, 1]},
        {"seeds": [2**32]},
        {"checkpoints": [2, 1]},
        {"checkpoints": [1]},
        {"checkpoints": []},
        {"checkpoints": [0, 2]},
        {"checkpoints": [2, 2]},
        {"methods": ["legacy"]},
        {"methods": ["phase", "phase"]},
        {"methods": ["phase", "random"]},
        {"baseline": "unknown"},
        {"max_tokens": -5},
        {"slots": True},
        {"founders": 3},
        {"transcripts": {}},
        {"replay": {}},
        {"test": [0]},
        {"api_key": "never"},
        {"tasks": {}},
    ],
)
def test_invalid_design(changes):
    with pytest.raises((ValueError, TypeError)):
        config.build(spec(**changes))


@pytest.mark.parametrize("key", ["search", "validation", "research"])
def test_split_guard_in_every_panel(key):
    data = spec()
    panel = data["tasks"][TASK]
    frozen = json.loads(splits.MANIFEST.read_text())["scenes"][sim.PEG]
    for bad in (128, -1, True, *(seeds[0] for seeds in frozen.values())):
        panel[key] = [bad]
        with pytest.raises(ValueError):
            config.build(data)
    panel[key] = [1 if key != "search" else 4]
    with pytest.raises(ValueError, match="Overlapping"):
        config.build(data)


def test_kit_reconfiguration_overlap_rejected():
    seen = {}
    for seed in range(128):
        board = splits.kit_for_seed(seed, 512)
        if board in seen:
            break
        seen[board] = seed
    a, b = seen[board], seed
    c = next(x for x in range(128) if x not in (a, b))
    with pytest.raises(ValueError, match="kit boards"):
        config.build(
            spec(tasks={sim.PROCEDURAL: {"search": [a], "validation": [b], "research": [c]}})
        )


@pytest.mark.parametrize(
    ("key", "limit"), [("episodes", 6), ("live_calls", 1), ("completion_tokens", 127)]
)
def test_budget_rejected_before_io(tmp_path, local, key, limit):
    s = spec()
    s["budget"][key] = limit
    with pytest.raises(ValueError, match=key):
        runner.start(save(tmp_path, s), tmp_path / "run", live=True)
    assert not local[0] and not (tmp_path / "run").exists()


def test_refuse_live_accidents_or_missing_tape(tmp_path, local):
    cfg = save(tmp_path, spec())
    out = tmp_path / "run"
    with pytest.raises(ValueError, match="--live"):
        runner.start(cfg, out)
    with pytest.raises(ValueError, match="--live"):
        runner.start(EXAMPLES / "stack-replay.json", out, live=True)
    with pytest.raises(ValueError, match="stop boundary"):
        runner.start(cfg, out, live=True, stop_after=3)
    with pytest.raises(ValueError, match="Duplicate configuration"):
        cfg.write_text('{"id":"a","id":"b"}')
        config.read(cfg)
    assert not out.exists() and not local[0]


def test_prompt_limit_before_provider(tmp_path, local):
    with pytest.raises(ValueError, match="prompt byte"):
        runner.start(save(tmp_path, spec(max_prompt_bytes=1)), tmp_path / "run", live=True)
    assert not local[0]


def test_frozen_panels_and_multi_task_accounting():
    tasks = {
        t: {"search": [0, 1], "validation": [2, 3], "research": [4, 5, 6]} for t in (TASK, sim.PEG)
    }
    plan = config.build(spec(tasks=tasks, seeds=[1, 3], methods=["phase", "clearance"]))
    assert len(plan.jobs) == 8
    assert plan.budget["episode_slots"] == {"search": 32, "validation": 32, "research": 24}
    assert plan.budget["live_calls"] == 12
    assert all(
        j.config.split == "development" and set(j.config.scenes) == {0, 1} for j in plan.jobs
    )


@pytest.mark.parametrize("entry", [False, True])
def test_peg_camera_option_is_shared_by_methods_and_frozen_in_replay(
    tmp_path, local, monkeypatch, entry
):
    calls, responses = local
    design = spec(methods=["phase", "clearance"])
    scenes = design["tasks"].pop(TASK)
    scenes["camera_clearance"] = True
    scenes["placement_entry"] = entry
    design["tasks"][sim.PEG] = scenes
    monkeypatch.setattr(Scene.spec, "id", sim.PEG)
    monkeypatch.setattr(sim, "layout_hash", sim.state_hash)
    monkeypatch.setattr(sim, "milestones", lambda *_: {})
    responses.append(source())
    for job in config.build(design).jobs:
        responses.append(change("place" if job.method == "phase" else "grasp"))
    detected = []
    original = tracking.Diagnosis.finish

    def finish(self, *args):
        detected.append((self.camera, self.entry is not None))
        return original(self, *args)

    monkeypatch.setattr(tracking.Diagnosis, "finish", finish)
    root, result = runner.start(save(tmp_path, design), tmp_path / "camera", live=True)
    assert len(calls) == 3 and detected == [(True, entry)] * 8
    assert all("58 mm" in c["messages"][1]["content"] for c in calls)
    assert all(("placement_entry" in c["messages"][1]["content"]) == entry for c in calls)
    assert all("camera_link" not in str(c) for c in calls)
    plan, tapes = config.read(root / "replay.json")
    assert all(j.config.camera_clearance for j in plan.jobs)
    assert all(tape["config"]["camera_clearance"] for tape in tapes.values())
    assert all(j.config.placement_entry == entry for j in plan.jobs)
    assert all(("placement_entry" in tape["config"]) == entry for tape in tapes.values())
    _, checked = runner.start(root / "replay.json", tmp_path / "repeat")
    assert result["outcomes"] == checked["outcomes"]
    assert len(calls) == 3
    for task, flag in ((TASK, True), (sim.PROCEDURAL, True), (sim.PEG, "yes")):
        with pytest.raises(ValueError, match="Camera clearance"):
            config.build(spec(tasks={task: {**scenes, "camera_clearance": flag}}))
    for camera, timing in ((False, True), (True, 1)):
        with pytest.raises(ValueError, match="Placement entry"):
            config.build(
                spec(
                    tasks={
                        sim.PEG: {**scenes, "camera_clearance": camera, "placement_entry": timing}
                    }
                )
            )


def test_random_draw_ignores_geometry_and_preserves_nonplacement():
    evidence = rules.review([trial(0), trial(1)])
    cfg = population.Config(TASK, 4, condition="random", redirect_probability=0.5)
    draws = [rules.random_draw(replace(cfg, seed=s), 2) for s in range(35)]
    assert min(draws) < 0.5 < max(draws)
    assert rules.allowed(cfg, evidence, 2) == rules.allowed(cfg, {**evidence, "redirect": False}, 2)
    assert rules.allowed(replace(cfg, redirect_probability=1), evidence, 2) == "grasp"
    assert rules.allowed(replace(cfg, redirect_probability=0), evidence, 2) == "place"
    for phase in ("perceive", "transport", "grasp", None):
        assert rules.allowed(cfg, {"phase": phase}, 3) == phase
    for rate in (-1, 1.1, None, float("nan"), True):
        with pytest.raises(ValueError, match="probability"):
            replace(cfg, redirect_probability=rate)


def test_full_matrix_shared_prompts_selection_replay_and_comparison(tmp_path, local, monkeypatch):
    calls, responses = local
    methods = ["phase", "clearance", "random", "unrestricted"]
    design = spec(methods=methods, seeds=[77, 78])
    design["tasks"][TASK]["redirect_probability"] = 1
    # Tailor a real four-function reply to whichever method goes first.
    complete = deepseek.complete

    def reply(body):
        user = body["messages"][-1]["content"]
        if "Design an initial policy" in user:
            responses.append(source())
        else:
            responses.append(change("place" if "body of place" in user else "grasp"))
        return complete(body)

    monkeypatch.setattr(deepseek, "complete", reply)
    cfg = save(tmp_path, design)
    out = tmp_path / "one"
    _, paused = runner.start(cfg, out, live=True, stop_after=3)
    assert paused is None
    assert records.history(tmp_path)[0]["proposals"] == 3
    assert not list((out / "panels").rglob("*.json"))
    cfg.write_text("invalid after freeze")
    with pytest.raises(ValueError, match="--live"):
        runner.advance(out)
    with logs.locked(out), pytest.raises(RuntimeError, match="already in use"):
        runner.advance(out, live=True)
    result = runner.advance(out, live=True)
    assert records.history(tmp_path)[0]["finished"]
    assert result == runner.advance(out)
    usage = result["usage"]
    assert usage["proposals"] == 16
    assert usage["search_calls"] == 32
    assert usage["validation_calls"] == 16 and usage["research_calls"] == 8
    # Each seed uses one founder and three edits. Random p=1 matches clearance.
    assert usage["live_calls"] == len(calls) == 8
    assert usage["live_input_tokens"] == 80 and usage["shared"] == 8
    assert usage["output_tokens"] == 320
    assert sum("Design an initial policy" in c["messages"][1]["content"] for c in calls) == 2
    for j in result["jobs"]:
        win = j["method"] != "phase"
        assert j["selected_at"] == (2 if win else 1)
        assert j["auc"] == (0.25 if win else 0)
        assert j["research_rate"] == float(win)
        assert j["research"]["slot"] == j["selected_at"]
        assert j["decisions"][0]["flagged"]
        assert j["decisions"][0]["redirected"] == (j["method"] in ("random", "clearance"))
        assert set(j["resets"]) == {"0", "1", "3", "4"}
    assert result["statistics"][TASK]["clearance"]["paired"]["research_rate"]["ci95"] == [1, 1]
    stats = result["statistics"][TASK]
    exposure = stats["phase"]["opportunities"]
    assert exposure["eligible_searches"] == 2 and exposure["unique_eligible"] == 1
    assert exposure["flag_rate"] == 1 and exposure["redirect_rate"] == 0
    assert exposure["proposals_per_eligible_parent"] == 4
    assert exposure["search_slots_per_eligible_parent"] == 8
    assert stats["random"]["opportunities"]["redirect_rate"] == 1
    controls = stats["clearance"]["controls"]
    assert set(controls) == {"unrestricted", "random"}
    assert controls["random"]["research_rate"]["values"] == [0, 0]
    assert all("private-token" not in p.read_text() for p in out.rglob("*.json"))
    report.render(out)
    assert len(list(csv.DictReader((out / "checkpoints.csv").read_text().splitlines()))) == 16
    searches = list(csv.DictReader((out / "search.csv").read_text().splitlines()))
    assert len(searches) == 32 and all(r["attempted"] == "1" for r in searches)
    assert all(r["actions_hash"] and r["reset_hash"] and r["policy"] for r in searches)
    assert sum(int(r["ik_calls"]) for r in searches) == usage["ik_calls"]
    panels = list(csv.DictReader((out / "panels.csv").read_text().splitlines()))
    assert len(panels) == 24 and sum(p["panel"] == "research" for p in panels) == 8
    assert sum(int(p["score"]) for p in panels) == 12
    assert all(p["score"] == str(int(p["outcome"] == "success")) for p in panels)
    assert all(p["actions_hash"] and p["reset_hash"] for p in panels)
    edits = list(csv.DictReader((out / "decisions.csv").read_text().splitlines()))
    assert len(edits) == 8
    assert all(e["parent_ik_calls"] == "28" and e["stable_holds"] == "2" for e in edits)
    assert all(json.loads(e["clearance_checks"]) == {"redirect": 2} for e in edits)
    md = (out / "report.md").read_text()
    assert "100.0 pp" in md and "Clearance minus random" in md
    assert "planned probability of 100.0%" in md
    assert "<svg" in (out / f"{TASK}.svg").read_text()
    assert records.results(out)[1] == result

    def forbidden(*args):
        pytest.fail("Attempted model access during offline reproduction")

    monkeypatch.setattr(deepseek, "complete", forbidden)
    monkeypatch.setattr(deepseek, "token", forbidden)
    other, replay = runner.start(out / "replay.json", tmp_path / "second")
    assert replay["statistics"] == result["statistics"] and replay["usage"]["live_calls"] == 0
    compared = comparison.compare(out, other)
    assert len(compared["rows"]) == 4
    assert all(
        r["same_founders"] and r["paired"]["research_rate"]["mean"] == 0 for r in compared["rows"]
    )
    assert "same founder programs" in comparison.markdown(compared)


def test_exported_replay_reuses_original_public_frames(tmp_path, local, monkeypatch):
    calls, responses = local
    responses.extend([source(), change("place")])
    root, first = runner.start(save(tmp_path, spec()), tmp_path / "a", live=True)
    original_reset = Scene.reset

    def rounded_reset(self, **kwargs):
        obs, info = original_reset(self, **kwargs)
        obs.cameras["hand_camera"].rgb.flat[0] ^= 1
        return obs, info

    monkeypatch.setattr(Scene, "reset", rounded_reset)
    target, second = runner.start(root / "replay.json", tmp_path / "b")
    assert first["outcomes"] == second["outcomes"]
    assert first["jobs"][0]["resets"] == second["jobs"][0]["resets"]
    assert second["jobs"][0]["research"]["trials"][0]["rounded_channels"] == 1
    assert comparison.compare(root, target)["rows"][0]["paired"]["research_rate"]["mean"] == 0
    starts = target / "searches" / TASK / "11" / "phase" / "starts"
    assert {p.name for p in starts.iterdir()} == {"0.bin", "1.bin"}
    assert len(calls) == 2 and second["usage"]["live_calls"] == 0


def test_replay_checks_input_frames_and_panel_outcomes(tmp_path, local):
    calls, responses = local
    responses.extend([source(), change("place")])
    root, _ = runner.start(save(tmp_path, spec()), tmp_path / "a", live=True)
    replay = json.loads((root / "replay.json").read_text())
    altered = root / "altered.json"
    replay["replay"]["outcomes"] = "0" * 64
    altered.write_text(json.dumps(replay))
    with pytest.raises(ValueError, match="outcomes differ"):
        runner.start(altered, tmp_path / "b")
    assert not (tmp_path / "b" / "results.json").exists()
    frame = root / next(iter(replay["replay"]["frames"]))
    data = bytearray(frame.read_bytes())
    data[-1] ^= 1
    frame.write_bytes(data)
    with pytest.raises(ValueError, match="reset changed"):
        runner.start(root / "replay.json", tmp_path / "c")
    assert not (tmp_path / "c").exists()
    replay["replay"]["frames"]["../unexpected.bin"] = "0" * 64
    with pytest.raises(ValueError, match="unknown keys"):
        config.build(replay)
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("founder", "outcome"), [(source(), "terminated"), (change("grasp"), "success")]
)
def test_replay_selected_source_and_only_existing_research_scenes(
    tmp_path, local, capsys, founder, outcome
):
    calls, responses = local
    responses.extend([founder, change("place")])
    root, original = runner.start(save(tmp_path, spec()), tmp_path / "a", live=True)
    key = original["jobs"][0]["key"]
    exported = tmp_path / "source.py"
    cli("export", root, "--job", key, "--output", exported)
    selected = original["jobs"][0]["research"]["slot"]
    assert (
        exported.read_bytes()
        == (logs.folder(root / "searches" / key, selected) / "program.py").read_bytes()
    )
    cli("replay", root, "--job", key, "--scene", 4)
    assert f"Verified {key}, scene 4, {outcome}" in capsys.readouterr().out
    for other in (0, 3, 5, 128):
        with pytest.raises(ValueError, match="completed research"):
            runner.replay(root, key, other)
    with pytest.raises(ValueError, match="listed"):
        runner.replay(root, "../bad", 4)
    assert records.results(root)[1] == original and len(calls) == 2


def test_same_request_shared_then_first_divergence_ends_sharing(tmp_path, local):
    calls, responses = local
    # One scene cannot trigger the repeated-failure rule, so all three edits
    # have identical prompts. Each policy must still execute.
    responses.extend([source(), change("grasp"), change("place")])
    data = spec(methods=["phase", "clearance", "unrestricted"])
    data["tasks"][TASK]["search"] = [0]
    root, result = runner.start(save(tmp_path, data), tmp_path / "all", live=True)
    assert len(calls) == 2 and result["usage"]["shared"] == 4
    assert result["usage"]["search_calls"] == 6
    assert all(r["selected_at"] == 2 for r in result["jobs"])
    assert all(
        row["opportunities"]["flag_rate"] is None for row in result["statistics"][TASK].values()
    )
    assert len(list(root.rglob("program.py"))) == 6


def test_random_retry_keeps_first_edit_when_next_draw_would_differ(tmp_path, local, monkeypatch):
    calls, responses = local
    monkeypatch.setattr(rules, "random_draw", lambda c, s: 0.1 if s == 2 else 0.9)
    responses.extend([source(), change("place"), change("grasp")])
    data = spec(methods=["random"], baseline="random", slots=3, checkpoints=[3])
    data["tasks"][TASK]["redirect_probability"] = 0.5
    root, r = runner.start(save(tmp_path, data), tmp_path / "retry", live=True)
    assert len(calls) == 3
    assert "body of grasp" in calls[-1]["messages"][1]["content"]
    job = r["jobs"][0]
    assert job["statuses"] == ["evaluated", "invalid", "evaluated"]
    assert len(job["decisions"]) == 1
    assert job["research_rate"] == 1
    assert job["decisions"][0]["draw"] == 0.1
    inputs, _ = config.read(root / "replay.json")
    assert inputs.jobs[0].config.redirect_probability == 0.5


@pytest.mark.parametrize("phase", ["place", "grasp"])
def test_timing_survives_abrupt_session_loss_without_charging_downtime(
    tmp_path, local, monkeypatch, phase
):
    from types import SimpleNamespace

    from experiments import dashboard

    calls, responses = local
    responses.extend([source(), change(phase)])
    out = tmp_path / "interrupted-timer"
    # One proposal before stopping. Simulate losing the session close write.
    # Resume much later, finishing a proposal, two validations and one research panel.
    # The second slot only allows placement. An invalid edit consumes its
    # budget without simulating and has no checkpoint between episodes.
    inner = [800.5] if phase == "place" else []
    times = iter([0, 0, 2, 3, 5, 800, 800, *inner, 801, 802, 803, 804, 805])
    monkeypatch.setattr(records, "time", SimpleNamespace(perf_counter=lambda: next(times)))
    timing = out / "timing.json"
    checkpoints = []
    write = logs.write

    def observe(path, data):
        if path == timing:
            checkpoints.append(data)
        write(path, data)

    monkeypatch.setattr(logs, "write", observe)
    runner.start(save(tmp_path, spec()), out, live=True, stop_after=1)
    assert logs.read(timing) == {"active_s": 5, "running": False, "partial": False}
    write(timing, checkpoints[-2])
    result = runner.advance(out, live=True)
    saved = [3.5] if phase == "place" else []
    assert [c["active_s"] for c in checkpoints] == [0, 2, 3, 5, 3, *saved, 4, 5, 6, 7, 8]
    assert logs.read(timing) == {"active_s": 8, "running": False, "partial": True}
    assert result["active_s"] == 8 and result["partial_time"]
    assert result["replayable"] and len(calls) == 2
    assert "at least 8.00 s" in report.render(out).read_text()
    assert dashboard.snapshot(tmp_path)[0]["partial_time"]
    audit.audit(out)
    write(out / "results.json", {**result, "partial_time": False})
    with pytest.raises(ValueError, match="partial time"):
        audit.audit(out)


def test_interrupted_request_on_resume_is_charged_once(tmp_path, local, monkeypatch):
    calls, responses = local
    out = tmp_path / "interrupted"
    responses.extend([source(), change("grasp")])
    complete = deepseek.complete

    def flaky(body):
        reply = complete(body)
        if len(calls) == 1:
            raise OSError("private-token")
        return reply

    monkeypatch.setattr(deepseek, "complete", flaky)
    with pytest.raises(RuntimeError, match="without resending") as exc:
        runner.start(save(tmp_path, spec()), out, live=True)
    assert "private-token" not in str(exc.value)
    assert not logs.read(out / "timing.json")["running"]
    result = runner.advance(out, live=True)
    assert not result["partial_time"]
    assert result["usage"]["interrupted"] == 1 and result["usage"]["unknown_usage"] == 1
    counts = audit.audit(out, allow_interrupted=True)
    assert counts["missing_replies"] == 1 and counts["unfinished_attempts"] == 0
    assert len(calls) == 2 and result["usage"]["live_calls"] == 2
    assert not result["replayable"] and not (out / "replay.json").exists()


def test_interrupted_scoring_never_rebills_and_stays_visible(tmp_path, local, monkeypatch):
    calls, responses = local
    responses.extend([source(), change("place")])
    original = evaluation.evaluate
    scenes = []

    def record(env, source, seed, **kw):
        scenes.append(seed)
        if seed == 3 and scenes.count(3) == 1:
            raise RuntimeError("interrupted panel")
        return original(env, source, seed, **kw)

    monkeypatch.setattr(evaluation, "evaluate", record)
    out = tmp_path / "interruption"
    with pytest.raises(RuntimeError, match="interrupted panel"):
        runner.start(save(tmp_path, spec()), out, live=True)
    result = runner.advance(out, live=True)
    assert len(calls) == 2 and scenes == [0, 1, 0, 1, 3, 3, 4]
    assert result["usage"]["validation_calls"] == 2
    assert result["usage"]["interrupted"] == 1
    assert not result["replayable"]
    assert not (out / "replay.json").exists()
    with pytest.raises(ValueError, match="uninterrupted"):
        audit.audit(out)
    counts = audit.audit(out, allow_interrupted=True)
    assert counts["unfinished_attempts"] == 1
    assert counts["episodes"] == 6 and counts["missing_replies"] == 0
    report.render(out)
    rows = list(csv.DictReader((out / "panels.csv").read_text().splitlines()))
    interrupted = [p for p in rows if p["panel_status"] == "interrupted"]
    assert interrupted and all(p["score"] == "0" for p in interrupted)


def test_empty_archive_consumes_slots_and_invalid_is_reported(tmp_path, local):
    calls, responses = local
    responses.extend(["broken", "broken"])
    root, r = runner.start(save(tmp_path, spec()), tmp_path / "empty", live=True)
    job = r["jobs"][0]
    assert job["selected_at"] is None and job["research"]["status"] == "empty"
    with pytest.raises(ValueError, match="no controller"):
        cli("export", root, "--job", job["key"], "--output", tmp_path / "empty.py")
    audited = audit.audit(root)
    assert audited["charged"] == 7 and audited["episodes"] == 0
    assert job["research_rate"] == job["auc"] == 0 and len(calls) == 2
    assert r["usage"]["charged_research"] == 1 and r["usage"]["invalid"] == 2
    assert not any(r["usage"][f"{k}_calls"] for k in ("search", "validation", "research"))
    assert "empty" in (text := report.render(root).read_text())
    assert not (root / "decisions.csv").exists()
    unused = list(csv.DictReader((root / "search.csv").read_text().splitlines()))
    assert len(unused) == 4 and all(
        r["attempted"] == "0" and not r["outcome"] and r["status"] == "invalid" for r in unused
    )
    panels = list(csv.DictReader((root / "panels.csv").read_text().splitlines()))
    assert len(panels) == 3
    assert all(
        p["panel_status"] == "empty" and p["score"] == "0" and not p["outcome"] for p in panels
    )
    assert "undefined" in text
    exposure = r["statistics"][TASK]["phase"]["opportunities"]
    assert exposure["flag_rate"] is exposure["redirect_rate"] is None
    assert exposure["search_slots_per_eligible_parent"] is None


def test_audit_rechecks_scores_even_when_checksums_agree(tmp_path, local, monkeypatch, capsys):
    calls, responses = local
    responses.extend([source(), change("place")])
    root, result = runner.start(save(tmp_path, spec()), tmp_path / "study", live=True)

    def forbid(*args):
        pytest.fail("An audit must be read only and offline")

    monkeypatch.setattr(sim, "make_env", forbid)
    monkeypatch.setattr(deepseek, "token", forbid)
    monkeypatch.setattr(deepseek, "complete", forbid)
    monkeypatch.setattr(evaluation, "evaluate", forbid)
    cli("verify", root, "--audit")
    assert '"episodes": 7' in capsys.readouterr().out
    assert audit.audit(root)["state_hashes"] == 21 and len(calls) == 2
    path = root / "results.json"
    result["jobs"][0]["selected_at"] = 100
    logs.write(path, result)
    assert records.results(root)[1] == result
    with pytest.raises(ValueError, match="selected_at"):
        audit.audit(root)
    result["jobs"][0]["selected_at"] = 1
    result["jobs"][0]["research"]["successes"] += 1
    logs.write(path, result)
    with pytest.raises(ValueError, match="research"):
        audit.audit(root)


def test_cli_history_conclusion_integrity_and_reproducibility(tmp_path, local, capsys):
    calls, responses = local
    responses.extend([source(), change("place")])
    path = save(tmp_path, spec())
    out = tmp_path / "records"
    cli("plan", path)
    assert json.loads(capsys.readouterr().out)["budget"]["episodes"] == 7
    cli("run", path, "--live", "--output", out, "--stop-after", 1)
    assert not (out / "results.json").exists()
    with pytest.raises(FileExistsError):
        cli("run", path, "--live", "--output", out)
    cli("resume", out, "--live")
    assert len(calls) == 2
    before = (out / "results.json").read_bytes()
    svg = (out / f"{TASK}.svg").read_bytes()
    cli("report", out)
    assert svg == (out / f"{TASK}.svg").read_bytes()
    cli(
        "conclude", out, "--finding", "First", "--analysis", "Missed", "--next-hypothesis", "Second"
    )
    assert "First" in (out / "report.md").read_text()
    with pytest.raises(FileExistsError):
        records.conclude(out, "Extra", "rewrite", "New study")
    cli("verify", out)
    assert before == (out / "results.json").read_bytes()
    capsys.readouterr()
    cli("history", tmp_path, "--json")
    assert json.loads(capsys.readouterr().out)[0]["proposals"] == 2
    cli("compare", out, out, "--json")
    assert json.loads(capsys.readouterr().out)["rows"][0]["paired"]["auc"]["mean"] == 0
    program = next((out / "searches").rglob("program.py"))
    program.write_text("changed")
    for cmd in ("verify", "report", "resume"):
        with pytest.raises(ValueError, match="records changed"):
            cli(cmd, out)


def test_tampered_design_and_corrupt_search_never_billed(tmp_path, local, monkeypatch):
    calls, responses = local
    responses.append(source())
    out, _ = runner.start(save(tmp_path, spec()), tmp_path / "work", live=True, stop_after=1)
    with monkeypatch.context() as m:
        m.setattr(records, "code", lambda: {"different": "snapshot"})
        with pytest.raises(ValueError, match="original checkout"):
            runner.advance(out, live=True)
    with monkeypatch.context() as m:
        data = logs.read(out / "manifest.json")
        data["spec"]["tasks"][TASK]["validation"] = [128]
        root_read = logs.read
        m.setattr(logs, "read", lambda p: data if p == out / "manifest.json" else root_read(p))
        with pytest.raises(ValueError, match="development"):
            runner.advance(out, live=True)
    program = next((out / "searches").rglob("program.py"))
    program.write_text("altered")
    with pytest.raises(ValueError, match="artifact"):
        runner.advance(out, live=True)
    assert len(calls) == 1


def test_reject_incomplete_or_mismatched_tapes_before_start():
    plan, tapes = config.read(EXAMPLES / "peg-replay.json")
    key = next(iter(tapes))
    with pytest.raises(ValueError, match="Missing"):
        config.check_tapes(plan, {})
    fake = tapes[key]
    fake["config"]["split"] = "search"
    with pytest.raises(ValueError, match="configuration mismatch"):
        config.check_tapes(plan, tapes)
    fake["config"]["split"] = "development"
    fake["turns"][0]["request"] = "changed"
    with pytest.raises(ValueError, match="Unmatched founder"):
        config.check_tapes(plan, tapes)


def test_compare_changed_panels_is_descriptive_only(tmp_path, local):
    _, responses = local
    responses.extend([source(), change("place")] * 2)
    a, _ = runner.start(save(tmp_path, spec()), tmp_path / "first", live=True)
    altered = spec(id="second")
    altered["tasks"][TASK]["research"] = [5]
    b, _ = runner.start(save(tmp_path, altered), tmp_path / "second", live=True)
    data = comparison.compare(a, b)
    assert data["rows"][0]["issues"] == ["different scene panels"]
    assert "paired" not in data["rows"][0]


def test_statistics_average_mani_tasks_by_paired_seed_and_keep_tool_separate():
    cfg = spec(
        methods=["phase", "clearance"],
        seeds=[1, 2],
        tasks={
            task: {"search": [0, 1], "validation": [3], "research": [4]}
            for task in (sim.PEG, sim.PROCEDURAL, sim.TOOLHANG)
        },
    )
    plan = config.build(cfg)
    jobs = []
    for job in plan.jobs:
        gain = {sim.PEG: [0, 1], sim.PROCEDURAL: [1, 0], sim.TOOLHANG: [0, 0]}[job.config.task][
            job.config.seed - 1
        ]
        scores = dict.fromkeys(analysis.METRICS, gain if job.method == "clearance" else 0)
        jobs.append(
            {
                "key": job.key,
                **scores,
                "decisions": [],
                "usage": {
                    "live_calls": 0,
                    "live_output_tokens": 0,
                    "charged_search": 4,
                    "charged_validation": 2,
                    "charged_research": 1,
                },
            }
        )
    data = analysis.aggregate(plan, jobs)
    assert data["maniskill_paired"]["clearance"]["research_rate"]["ci95"] == [0.5, 0.5]
    assert data["statistics"][sim.TOOLHANG]["clearance"]["paired"]["research_rate"]["values"] == [
        0,
        0,
    ]
    assert analysis.estimate([0.5])["ci95"] is None


@pytest.mark.parametrize("fail_at", [1, 5])
def test_interrupted_shared_start_does_not_duplicate_model_calls(
    tmp_path, local, monkeypatch, fail_at
):
    calls, responses = local
    responses.extend([source(), change("grasp"), change("place")])
    original = evaluation.evaluate
    scenes = []

    def interrupt(env, source, seed, **kw):
        scenes.append(seed)
        if len(scenes) == fail_at:
            raise RuntimeError("interruption")
        return original(env, source, seed, **kw)

    monkeypatch.setattr(evaluation, "evaluate", interrupt)
    dest = tmp_path / "interrupted-start"
    plan = spec(methods=["phase", "clearance"])
    with pytest.raises(RuntimeError, match="interruption"):
        runner.start(save(tmp_path, plan), dest, live=True)
    result = runner.advance(dest, live=True)
    assert result["usage"]["interrupted"] == 1 and not result["replayable"]
    assert result["usage"]["live_calls"] == len(calls) == 3
    assert result["usage"]["shared"] == 1
    report.render(dest)
    with pytest.raises(ValueError, match="uninterrupted"):
        parents.collect(dest)
    partial = audit.audit(dest, allow_interrupted=True)
    assert partial["unfinished_attempts"] == 1
    assert partial["missing_replies"] == 0
    rows = list(csv.DictReader((dest / "search.csv").read_text().splitlines()))
    missing = [r for r in rows if r["status"] == "interrupted"]
    assert [r["attempted"] for r in missing] == ["1", "0"]
    assert not any(r["outcome"] or r["actions_hash"] for r in missing)


def test_partial_archive_preserves_prefix_without_credit_or_rebilling(tmp_path, local, monkeypatch):
    from report import evidence, recheck

    calls, responses = local
    responses.extend([source(), change("place")])
    original = evaluation.evaluate
    seen = []

    def interrupt(env, source, seed, **kw):
        seen.append(seed)
        if len(seen) == 4:
            raise RuntimeError("interruption")
        return original(env, source, seed, **kw)

    monkeypatch.setattr(evaluation, "evaluate", interrupt)
    dest = tmp_path / "interrupted-search"
    with pytest.raises(RuntimeError, match="interruption"):
        runner.start(save(tmp_path, spec()), dest, live=True)
    result = runner.advance(dest, live=True)
    assert result["jobs"][0]["statuses"][-1] == "interrupted"
    assert not result["replayable"]
    assert result["usage"]["search_calls"] == 4
    assert len(calls) == 2
    archive = tmp_path / "partial.tar.xz"
    checked = evidence.pack(dest, archive)
    assert not checked["replayable"]
    assert checked["verified"]["unfinished_attempts"] == 1
    assert checked["verified"]["episodes"] == 6
    assert not (dest / "replay.json").exists()
    totals = evidence.index([archive])
    assert totals["assigned"] == totals["attempted"] == 7
    assert totals["executed"] == 6 and totals["interrupted_batches"] == 1
    repeat = recheck.repeat(dest, result["jobs"][0]["key"], 2)
    assert repeat["status"] == "interrupted" and repeat["credited_successes"] == 0
    assert [t["matched_original"] for t in repeat["trials"]] == [True, None]
    assert len(calls) == 2 and records.results(dest)[1] == result
    assert len(calls) == 2
    folder = next((dest / "searches").glob("*/*/*/slots/0002"))
    assert (folder / "0.json").exists() and not (folder / "1.json").exists()
    logs.write(folder / "attempt.json", {"seed": 0})
    with pytest.raises(ValueError, match="interrupted scene"):
        audit._trials(folder, TASK, None, [0, 1], {}, {}, allow_partial=True)


def test_missing_previous_search_never_triggers_new_requests(tmp_path, local):
    calls, responses = local
    responses.extend([source(), change("place")])
    out, _ = runner.start(save(tmp_path, spec()), tmp_path / "reserved", live=True, stop_after=1)
    searched = next((out / "searches").glob("*/*/*"))
    searched.rename(tmp_path / "moved")
    with pytest.raises(ValueError, match="Missing reserved search"):
        runner.advance(out, live=True)
    assert len(calls) == 1


def test_no_cross_task_sharing_and_plateau_keeps_earliest(tmp_path, local):
    calls, responses = local
    tasks = {
        t: {"search": [0, 1], "validation": [3], "research": [4]} for t in (TASK, sim.WARMUPS[1])
    }
    responses.extend([source(), change("place")] * 2)
    root, data = runner.start(save(tmp_path, spec(tasks=tasks)), tmp_path / "tasks", live=True)
    assert len(calls) == 4
    assert calls[0]["messages"] != calls[2]["messages"]
    assert len(data["statistics"]) == 2 and all(r["selected_at"] == 1 for r in data["jobs"])
    assert len(list((root / "panels").glob("*/starts"))) == 2


def test_first_eligible_parent_frozen_before_children(tmp_path, local, monkeypatch):
    calls, responses = local
    responses.extend([source(), "invalid", change("place")] * 2)
    design = spec(slots=3, checkpoints=[1, 3], seeds=[11, 12])
    root, _ = runner.start(save(tmp_path, design), tmp_path / "study", live=True)
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("No token needed"))
    original = records.evidence_hash(root)
    target = tmp_path / "cohort.json"
    cli("parents", root, "--output", target)
    data = logs.read(target)
    counts = data["summary"]
    assert counts["searches"] == 2 and counts["without_eligible_parent"] == 0
    assert counts["first_eligible"]["flagged"] == 2
    assert counts["first_eligible"]["unique_sources"] == 1
    assert counts["all_decisions"]["eligible"] == 2  # Rejected-child retries are excluded.
    assert len(data["evidence"]) == 1
    for selection in data["searches"]:
        first = selection["first"]
        assert first["slot"] == 2 and first["parent"] == 1
        block = data["evidence"][first["evidence"]]
        assert logs.digest(block) == first["evidence"]
        assert sorted(block["resets"]) == ["0", "1"]
        grasp, place = (block["prompts"][p] for p in ("grasp", "place"))
        assert json.dumps(grasp).replace("body of grasp.", "body of place.") == json.dumps(place)
        for private in (
            "layout_hash",
            "milestones",
            "state_hashes",
            "private-token",
            "private-trace",
            "private-simulator-field",
            "research_rate",
            "validation_rate",
        ):
            assert private not in target.read_text()
    assert parents.freeze(root, reference=target) == counts
    with pytest.raises(FileExistsError):
        parents.freeze(root, output=target)
    data["searches"].pop()
    logs.write(target, data)
    with pytest.raises(ValueError, match="differs"):
        parents.freeze(root, reference=target)
    assert records.evidence_hash(root) == original and len(calls) == 6


def test_collect_retains_search_with_no_opportunity(tmp_path, local):
    calls, responses = local
    responses.extend([source(), change("place")])
    data = spec()
    data["tasks"][TASK]["search"] = [0]
    root, _ = runner.start(save(tmp_path, data), tmp_path / "study", live=True)
    cohort = parents.collect(root)
    assert cohort["summary"]["without_eligible_parent"] == 1
    assert cohort["summary"]["all_decisions"]["flag_rate"] is None
    assert cohort["searches"][0]["first"] is None and not cohort["evidence"]
    with pytest.raises(ValueError, match="--task"):
        parents.collect(root, "bad")
    assert len(calls) == 2
