"""Run the paid code path with a fake provider, fake physics and development IDs."""

import hashlib
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from evaluator import protocol, sandbox
from evaluator import simulator as sim
from experiments import records
from search import engine, evaluation, logs, model
from search.repair import rules
from study import analysis, design, register, rehearsal, workflow
from tests.test_repair import trial
from tests.test_search import HOLD, source


@pytest.fixture
def study(tmp_path, monkeypatch):
    cfg = rehearsal.plan()
    cfg["id"] = design.ID
    cfg["groups"] = cfg["groups"][:1]
    cfg["panels"] = {sim.PEG: {"search": [0, 1], "validation": [3, 4], "test": [6, 7]}}
    cfg["budget"] = design.budget(cfg["groups"], cfg["panels"], 5, [3, 5])
    state = SimpleNamespace(
        cfg=cfg,
        root=tmp_path / "study",
        prompts=[],
        episodes=[],
        committed=False,
        fail_request=False,
        fail_scene=None,
        reject=False,
        invalid=False,
    )
    monkeypatch.setattr(register, "ROOT", state.root)
    monkeypatch.setattr(register, "SELECTION", tmp_path / "selection.json")
    monkeypatch.setattr(
        register,
        "verify",
        lambda **kw: {
            "id": design.ID,
            "plan": cfg,
            "simulators": {sim.PEG: {}},
            "hashes": {},
        },
    )
    revision = records._git("rev-parse", "HEAD")
    monkeypatch.setattr(register, "publication", lambda _: revision)
    monkeypatch.setattr(register, "machine", dict)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    monkeypatch.setattr(deepseek, "complete", lambda *_: pytest.fail("Unexpected network access"))

    def check(receipt):
        if logs.read(register.SELECTION) != receipt or not state.committed:
            raise ValueError("uncommitted selection")
        return "sealed"

    def propose(body):
        state.prompts.append(body)
        if state.fail_request:
            state.fail_request = False
            raise OSError("private provider details")
        k = len(state.prompts)
        user = body["messages"][-1]["content"]
        code = source(f"mem['id']={k}\n    {HOLD}")
        if "with signature def " in user:
            phase = user.rsplit("with signature def ", 1)[1].split("(")[0]
            code = f"def {phase}(obs, mem, tick, cycle):\n    mem['id']={k}\n    {HOLD}"
            if state.reject:
                state.reject = False
                code = "pass"
        return {
            "source": "pass" if state.invalid else code,
            "model": model.MODEL,
            "finish_reason": "stop",
            "input_tokens": 11,
            "output_tokens": 2,
            "seconds": 0.001,
        }

    def evaluate(env, code, scene, *, diagnose, camera, entry):
        state.episodes.append(scene)
        if scene == state.fail_scene:
            state.fail_scene = None
            raise OSError("simulation stopped")
        assert diagnose == camera == entry == (scene in cfg["panels"][sim.PEG]["search"])
        assert 0 <= scene < 128
        frame = bytes([scene]) * protocol.frame_size(False)
        sensor = hashlib.sha256(frame).hexdigest()
        layout = str(scene)
        reset = "opaque-physics"
        path = env.path / f"{scene}.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = logs.digest([{}, layout, reset]).encode() + frame
        path.write_bytes(hashlib.sha256(blob).digest() + blob)
        won = scene == 6
        data = {
            "simulator": {},
            "policy": sandbox.identifier(code),
            "policy_timeout_s": evaluation.TIMEOUT,
            "capture": {"raw_sensor_sha256": sensor, "rounded_channels": 0},
            "success": won,
            "monitor": {"closest_mm": None, "events": {}},
            "episode": {
                "task": sim.PEG,
                "seed": scene,
                "state_hashes": [reset, "end"],
                "layout_hash": layout,
                "reset_sensor_hash": sensor,
                "actions": [[0] * 7],
                "elapsed_s": 0.02,
                "policy_s": 0.01,
                "limit": 100,
                "outcome": "success" if won else "truncated",
                "milestones": {},
            },
        }
        if diagnose:
            data.update(
                driver=["perceive"],
                diagnosis=trial(scene)["feedback"]["diagnosis"],
                cost={"geometry_s": 0.002, "ik_calls": 1},
            )
        return data

    monkeypatch.setattr(register, "check_selection", check)
    monkeypatch.setattr(model, "propose", propose)
    monkeypatch.setattr(
        sim,
        "make_env",
        lambda task, _: SimpleNamespace(spec=SimpleNamespace(id=task), close=lambda: None),
    )
    monkeypatch.setattr(sim, "metadata", lambda *_: {})
    monkeypatch.setattr(evaluation, "evaluate", evaluate)
    return state


def test_search_freezes_before_validation_and_test_waits_for_every_selection(study, monkeypatch):
    with pytest.raises(ValueError, match="--live"):
        workflow.run("search")
    assert workflow.run("search", live=True, stop=2) is None
    with pytest.raises(ValueError, match="seal"):
        workflow.run("validation")
    assert len(study.prompts) == 2 and study.episodes == [0, 1] * 2
    state = workflow.run("search", live=True)
    jobs = list(design.jobs(study.cfg))
    assert len(study.prompts) <= study.cfg["budget"]["live_call_cap"]
    assert {t for t in study.episodes} == {0, 1}
    for i, job in enumerate(jobs):
        rows = state["search"][job.key]["proposals"]
        assert [r["origin"] for r in rows[:3]] == ["shared" if i else "live"] * 3
        assert all(r["operation"] == "initialize" for r in rows) == (job.condition == "fresh")
        if job.condition == "fresh":
            assert [r["origin"] for r in rows[3:]] == ["live", "live"]
    assert all("opaque-physics" not in str(b) for b in study.prompts)
    live = len(study.prompts)
    attempts = len(study.episodes)
    assert workflow.run("search", live=True) == state
    assert len(study.episodes) == attempts

    def forbidden(*args, **kwargs):
        pytest.fail("A completed stage tried to use the provider")

    monkeypatch.setattr(deepseek, "token", forbidden)
    monkeypatch.setattr(model, "propose", forbidden)
    with pytest.raises(ValueError, match="cursor"):
        workflow.run("test")
    validation = workflow.run("validation")
    choices = validation["selection"]["programs"]
    assert len(choices) == 5 and all(c["checkpoint"] == 5 for c in choices.values())
    assert Counter(study.episodes)[3] == 10
    with pytest.raises(ValueError, match="uncommitted"):
        workflow.run("test")
    assert not (study.root / "test").exists()
    assert all(i < 6 for i in study.episodes)
    study.committed = True
    data = workflow.run("test")
    assert all(p["wins"] == 1 for p in data["test"].values())
    assert Counter(study.episodes)[6] == 5
    totals = analysis.costs(data)
    assert totals["live_requests"] == live and totals["live_input"] == 11 * live
    assert totals["attributed_input"] == 25 * 11 and totals["assigned"] == 80
    assert totals["unattempted"] == totals["lost_attempts"] == totals["unknown_live"] == 0
    assert totals["live_request_bytes"] == sum(len(json.dumps(b).encode()) for b in study.prompts)
    assert totals["statuses"] == {"evaluated": 25}
    assert workflow.run("test") == workflow.run("test", audit=True) == data
    assert Counter(study.episodes)[6] == 5 and len(study.prompts) == live
    forged = logs.read(study.root / "selection.json")
    forged["programs"].pop(jobs[-1].key)
    logs.write(study.root / "selection.json", forged)
    with pytest.raises(ValueError, match="selection receipt"):
        workflow.run("test")


def test_lost_provider_attempt_and_interrupted_evaluation_are_never_reissued(study):
    study.fail_request = True
    with pytest.raises(RuntimeError, match="Provider failure") as error:
        workflow.run("search", live=True)
    assert "private provider details" not in str(error.value)
    assert workflow.run("search", live=True, stop=1) is None
    assert len(study.prompts) == 1 and not study.episodes
    study.fail_scene = 1
    with pytest.raises(OSError):
        workflow.run("search", live=True, stop=2)
    assert workflow.run("search", live=True, stop=2) is None
    assert study.episodes == [0, 1]
    folder = study.root / "search" / next(design.jobs(study.cfg)).key
    assert logs.read(logs.folder(folder, 1) / "decision.json")["usage"] is None
    row = logs.read(logs.folder(folder, 2) / "decision.json")
    assert row["status"] == "interrupted" and row["simulator_calls"] == 2
    assert len(row["trials"]) == 1 and row["successes"] == 0


def test_test_interruption_loses_only_the_affected_assignment(study):
    workflow.run("search", live=True)
    workflow.run("validation")
    study.committed = True
    study.fail_scene = 6
    with pytest.raises(OSError):
        workflow.run("test")
    resumed = workflow.run("test")
    first = next(iter(resumed["test"].values()))
    assert [t["outcome"] for t in first["trials"]] == ["interrupted", "truncated"]
    assert Counter(study.episodes)[6] == Counter(study.episodes)[7] == 5
    assert resumed["stages"]["test"]["counts"]["lost_attempts"] == 1
    assert analysis.costs(resumed)["attempted"] == 80


def test_empty_search_stays_at_zero_without_opening_a_simulator(study):
    study.invalid = True
    search = workflow.run("search", live=True)
    assert all(not r["usage"]["elites"] for r in search["search"].values())
    validation = workflow.run("validation")
    assert all(p["policy"] is None for p in validation["selection"]["programs"].values())
    study.committed = True
    result = workflow.run("test")
    assert all(r["wins"] == 0 and len(r["trials"]) == 2 for r in result["test"].values())
    costs = analysis.costs(result)
    assert costs["assigned"] == costs["unattempted"] == 80 and not study.episodes
    assert costs["statuses"] == {"invalid": 25}
    assert costs["episodes"] == costs["native"] == costs["actions"] == 0


def test_rejected_edit_uses_another_slot_with_the_same_parent_and_random_draw(study):
    group = study.cfg["groups"][0]
    group["order"] = ["random"]
    # Find a seed where recomputing the coin on a retry would reverse the choice.
    for seed in range(100):
        group["seed"] = seed
        job = next(design.jobs(study.cfg))
        if rules.random_draw(job, 4) < job.redirect_probability <= rules.random_draw(job, 5):
            break
    else:
        pytest.fail("No discriminating random seed")
    study.cfg["budget"] = design.budget(study.cfg["groups"], study.cfg["panels"], 5, [3, 5])
    study.reject = True
    result = workflow.run("search", live=True)["search"][job.key]
    rejected, retry = result["proposals"][3:]
    assert rejected["status"] == "invalid" and rejected["operation"] == "mutate"
    assert retry["status"] == "evaluated" and retry["operation"] == "repair"
    assert rejected["anchor"] == retry["anchor"] == rejected["parent"] and retry["parent"] == 4
    assert rejected["allowed"] == retry["allowed"] == "grasp"
    assert len(result["decisions"]) == 1
    assert result["decisions"][0]["draw"] == rules.random_draw(job, 4)
    assert len(study.prompts) == 5 and len(study.episodes) == 8
    assert "last attempt was rejected" in study.prompts[-1]["messages"][1]["content"]


def test_identical_request_after_paths_diverge_does_not_share_a_reply(study, monkeypatch):
    group = study.cfg["groups"][0]
    group["order"] = ["phase", "clearance"]
    study.cfg["budget"] = design.budget(study.cfg["groups"], study.cfg["panels"], 5, [3, 5])
    original = engine._request

    def converge(root, job, history):
        if len(history) == 4:
            return {**original(root, job, []), "slot": 5}
        return original(root, job, history)

    monkeypatch.setattr(engine, "_request", converge)
    runs = workflow.run("search", live=True)["search"]
    a, b = [v["proposals"] for v in runs.values()]
    assert a[3]["allowed"] == "place" and b[3]["allowed"] == "grasp"
    assert a[4]["request_sha256"] == b[4]["request_sha256"]
    assert a[4]["origin"] == b[4]["origin"] == "live"
    assert a[4]["policy"] != b[4]["policy"]
    assert len(study.prompts) == 7


def test_oversize_prompt_costs_a_slot_but_no_request(study, monkeypatch):
    monkeypatch.setattr(design, "MAX_BYTES", 1)
    runs = workflow.run("search", live=True)["search"]
    assert not study.prompts and not study.episodes
    for run in runs.values():
        assert run["usage"]["charged_scenes"] == 10
        for row in run["proposals"]:
            assert row["origin"] == "oversize" and row["status"] == "invalid"
            assert row["usage"] == {"input": 0, "output": 0}
            assert row["request_bytes"] > 1 and "request limit" in row["diagnostic"]


@pytest.mark.parametrize(
    ("key", "value"),
    [("model", "different"), ("input_tokens", -1), ("output_tokens", 4097), ("output_tokens", 1.5)],
)
def test_unexpected_provider_model_or_usage_stops_before_execution(study, monkeypatch, key, value):
    actual = model.propose
    monkeypatch.setattr(model, "propose", lambda body: {**actual(body), key: value})
    for _ in range(2):
        with pytest.raises(ValueError, match="model or usage"):
            workflow.run("search", live=True)
    assert len(study.prompts) == 1 and not study.episodes
    assert not (study.root / "search" / "seal.json").exists()
