"""Exercise the camera treatment, blinding, budgets, resume paths and selection lock."""

import json
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from itertools import permutations
from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from collection import amendment
from evaluator import sandbox
from evaluator import simulator as sim
from report import entry_feedback
from search import engine, evaluation, logs, model, program
from study import design, register, rehearsal, searches, workflow
from tests.test_repair import trial
from tests.test_search import source
from wrist import analysis, capture, protocol, runner
from wrist.recheck import projected


def test_distinct_peg_panels_and_balanced_order():
    plan = protocol.schedule()
    assert plan == protocol.schedule()
    groups = plan["groups"]
    assert len(groups) == 40
    jobs = list(design.jobs(plan))
    assert len({j.key for j in jobs}) == 120
    assert {s.condition for s in jobs} == set(protocol.METHODS)
    panels = plan["panels"][sim.PEG]
    assert [len(panels[k]) for k in workflow.STAGES] == [8, 20, 45]
    pool = [s for starts in panels.values() for s in starts] + plan["probe_layouts"]
    pool += [g["seed"] for g in groups]
    assert len(set(pool)) == len(pool) == 145
    assert not set(pool) & protocol.excluded()
    for a, b in permutations(protocol.METHODS, 2):
        assert sum(g["order"].index(a) < g["order"].index(b) for g in groups) == 20
    for i in range(0, 36, 6):
        assert len({tuple(g["order"]) for g in groups[i : i + 6]}) == 6
    budget = plan["budget"]
    assert budget["proposal_slots"] == 1200
    assert budget["live_call_cap"] == 960
    assert budget["completion_token_cap"] == 960 * 4096
    assert budget["episodes"] == 19800
    assert plan["probe_cap"] == 7680


def test_pre_command_frame_only_accepted_once_even_on_last_action(monkeypatch):
    spy = []

    def step(observer, obs):
        observer.tick += 1
        observer.last = obs

    def observe(frame, observer):
        assert frame == observer.last == "before"
        spy.append((frame, observer.tick))
        return {"reason": "occluded"}

    monkeypatch.setattr(capture.Diagnosis, "__call__", step)
    monkeypatch.setattr(capture.peg_signal, "measure", observe)
    watcher = capture.PlacementObserver(sim.PEG, camera=True, entry=True)
    watcher("reset")
    for tag, obs in enumerate(("grasp", "transport", "before", "after")):
        watcher.phases.append(tag)
        watcher(obs)
    assert watcher.sample == entry_feedback.Entry(3, "occluded")
    watcher.phases.append(3)
    watcher("later")
    assert spy == [("before", 3)]
    with pytest.raises(ValueError, match="counts"):
        watcher("no command")


def test_no_executed_placement_is_missing():
    sample = capture.encode(entry_feedback.Entry(None, "no_command"))
    rec = {"driver": [0, 0, 1, 2], "cost": {capture.FIELD: sample}, "diagnosis": {}}
    assert capture.verify_entry(rec).tick is None
    rec["driver"].append(capture.PLACE)
    with pytest.raises(ValueError):
        capture.verify_entry(rec)


def test_typed_projection_rejects_private_fields_and_ignores_reference():
    data = {
        "entry": 4,
        "reason": "measured",
        "rigid": {"offset": [3, 5]},
        "wrist": {"offset": [1, 7]},
        "reference": {"offset": [88, 88]},
    }
    obs = projected(data)
    assert obs.change() == (-2, 2)
    assert capture.decode(capture.encode(obs)) == obs
    with pytest.raises(ValueError):
        capture.decode({**capture.encode(obs), "reference": [5, 6]})
    with pytest.raises(ValueError):
        capture.decode({**capture.encode(obs), "wrist": [0.0, float("nan")]})
    assert "88" not in entry_feedback.text([obs] * 8)


def _fixture(tmp_path, phase="place"):
    job = next(j for j in design.jobs(protocol.schedule()) if j.condition == "wrist")
    proposal = program.validate(source())
    path = logs.folder(tmp_path, 1)
    path.mkdir(parents=True)
    (path / "program.py").write_bytes(proposal.source)
    readings = []
    for i, seed in enumerate(job.scenes):
        item = trial(seed, phase)
        obs = entry_feedback.Entry(22, "measured", (907, -3), (907 + i, -4))
        item[capture.FIELD] = capture.encode(obs)
        readings.append(item)
    parent = {
        "slot": 1,
        "trials": readings,
        "status": "evaluated",
        "diagnostic": "",
        "successes": 0,
        "progress": 0,
        "behavior": "first",
        "policy": sandbox.identifier(proposal.source),
    }
    return job, [parent, {"slot": 2, "status": "interrupted"}, {"slot": 3, "status": "interrupted"}]


def test_augments_placement_and_its_retry_against_the_original_parent(tmp_path):
    job, history = _fixture(tmp_path)
    for operation in ("mutate", "repair"):
        before = deepcopy(history)
        a = capture.request(tmp_path, job, history)
        b = engine._request(tmp_path, replace(job, condition="phase"), history)
        assert a["operation"] == operation and a["edit"]["anchor"] == 1
        assert history == before
        assert a != b and analysis._strip(job, history, a) == b
        text = a["body"]["messages"][1]["content"]
        assert "[22 +7.0 -1.0]" in text
        assert "907" not in text and "wrist_entry" not in text
        assert all(str(seed) not in text for seed in job.scenes)
        assert "[22 +7.0 -1.0]" not in json.dumps(b)
        if operation == "mutate":
            history.append(
                {
                    "slot": 4,
                    "status": "invalid",
                    "diagnostic": "bad",
                    "edit": a["edit"],
                    "trials": [],
                }
            )
    history[0]["trials"].reverse()
    with pytest.raises(ValueError, match="panel order"):
        capture.request(tmp_path, job, history)


def test_identical_nonplacement_requests_and_shared_founders(tmp_path):
    job, history = _fixture(tmp_path, "grasp")
    phase = replace(job, condition="phase")
    fresh = replace(job, condition="fresh")
    for i in range(3):
        requests = [capture.request(tmp_path, j, history[:i]) for j in (job, phase, fresh)]
        assert requests[0] == requests[1] == requests[2]
    assert capture.request(tmp_path, job, history) == engine._request(tmp_path, phase, history)
    assert capture.request(tmp_path, fresh, history)["operation"] == "initialize"


def test_original_study_and_provider_remain_isolated(tmp_path):
    original = searches._search
    prev = workflow.Trials
    with pytest.raises(RuntimeError, match="unexpected"), runner.adapters():
        assert amendment.engine is not engine and evaluation.Diagnosis is capture.Diagnosis
        raise RuntimeError("unexpected failure")
    assert workflow.Trials is prev and searches._search is original and amendment.engine is engine
    for kwargs in ({"demo_root": register.ROOT}, {"demo_root": protocol.ROOT}):
        with pytest.raises(ValueError, match="separate"):
            runner.run("search", **kwargs)
    for stage, kwargs in (
        ("search", {}),
        ("test", {"live": True}),
        ("search", {"live": True, "demo_root": tmp_path}),
        ("search", {"audit": True, "live": True}),
    ):
        with pytest.raises(ValueError, match="--live"):
            runner.run(stage, **kwargs)


def test_all_rejections_keep_all_assignments_and_no_secret_reads(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A rehearsal tried to contact a model or use a simulator")

    for module, name in (
        (deepseek, "complete"),
        (deepseek, "token"),
        (model, "propose"),
        (sim, "make_env"),
    ):
        monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setattr(register, "machine", dict)
    plan = protocol.schedule()
    plan["id"] = rehearsal.ID
    monkeypatch.setattr(protocol, "schedule", lambda **kw: plan)

    def rejected(job, request):
        return {
            "source": "",
            "model": model.MODEL,
            "seconds": 0.0,
            "finish_reason": "length",
            "input_tokens": 42,
            "output_tokens": 4096,
        }

    monkeypatch.setattr(rehearsal, "fixture", rejected)
    root = tmp_path / "synthetic"
    assert runner.run("search", demo_root=root, stop=452) is None
    for stage in workflow.STAGES:
        runner.run(stage, demo_root=root)
    data = runner.run("test", demo_root=root, audit=True)
    summary = analysis.summarize(analysis.describe(data, root), data)
    usage = summary["usage"]
    assert usage["assigned"] == usage["unattempted"] == 19800
    assert usage["fixture_slots"] == 40 * 17
    assert usage["shared_slots"] == 40 * 13
    assert usage["live_requests"] == 0
    assert usage["statuses"] == {"invalid": 1200}
    assert Counter(r["policy"] for r in data["selection"]["programs"].values()) == {None: 120}
    assert summary["contrasts"]["wrist-phase"]["test"]["ties"] == 40
    # The audit must be able to detect substitutions even when all scores are zero.
    path = next((root / "search").rglob("request.json"))
    logs.write(path, {**logs.read(path), "parent": 42})
    with pytest.raises(ValueError, match="Different reconstructed"):
        runner.run("search", demo_root=root, audit=True)


def test_choices_require_the_original_commit_and_every_member(tmp_path, monkeypatch):
    monkeypatch.setattr(register, "PROJECT", tmp_path)
    monkeypatch.setattr(protocol, "SELECTION", tmp_path / "selection.json")
    with pytest.raises(ValueError, match="Commit"):
        protocol.selection({})
    logs.write(protocol.SELECTION, {"programs": {"one": {"slot": 2}}})
    with pytest.raises(ValueError, match="Commit"):
        protocol.selection({"programs": {}})
    with pytest.raises(ValueError, match="full Git|Commit"):
        protocol.selection(logs.read(protocol.SELECTION))


def test_freeze_is_immutable(tmp_path, monkeypatch):
    monkeypatch.setattr(protocol, "LOCK", tmp_path / "lock.json")
    logs.write(protocol.LOCK, {})
    with pytest.raises(FileExistsError):
        protocol.freeze()


@pytest.mark.sim
def test_observation_matches_replay_at_known_tick(tmp_path, monkeypatch):
    from contextlib import closing

    from report.peg_signal import Replay
    from search.resets import MatchedStarts

    monkeypatch.setattr(evaluation, "Diagnosis", capture.PlacementObserver)
    job = SimpleNamespace(task=sim.PEG)
    body = rehearsal.fixture(job, {"slot": 2})["source"]
    policy = program.validate(body).source
    with closing(sim.make_env(sim.PEG, False)) as env:
        shots = MatchedStarts(env, tmp_path)
        row = evaluation.evaluate(shots, policy, 2, diagnose=True, camera=True, entry=True)
        measured = capture.verify_entry(row)
        path = tmp_path / "2.json"
        logs.write(path, row)
        replay = Replay(env, tmp_path, replay=True).run(path, row)
        assert measured.reason == "measured" and measured == projected(replay)


def test_uncertain_reply_is_never_billed_again_and_scoring_requires_receipt(tmp_path, monkeypatch):
    cfg = protocol.schedule()
    cfg["groups"] = cfg["groups"][:1]
    cfg["budget"] = design.budget(cfg["groups"], cfg["panels"], 10, [5, 10])
    root = tmp_path / "synthetic"
    monkeypatch.setattr(protocol, "ROOT", root)
    monkeypatch.setattr(protocol, "SELECTION", tmp_path / "synthetic-selection.json")
    head = register.git("rev-parse", "HEAD").decode().strip()
    identity = {
        "id": protocol.ID,
        "plan": cfg,
        "registration": "fake",
        "commit": head,
        "simulators": {},
    }
    monkeypatch.setattr(protocol, "identity", lambda **kw: identity)
    monkeypatch.setattr(register, "machine", dict)
    monkeypatch.setattr(deepseek, "token", lambda: "fake")
    calls = []

    def lost_once(body):
        calls.append(logs.digest(body))
        if len(calls) == 1:
            raise TimeoutError("do not reveal secrets")
        return {
            "source": "",
            "model": model.MODEL,
            "seconds": 0.0,
            "finish_reason": "length",
            "input_tokens": 10,
            "output_tokens": 4096,
        }

    monkeypatch.setattr(model, "propose", lost_once)
    with pytest.raises(RuntimeError, match="Provider failure") as error:
        runner.run("search", live=True)
    assert "secrets" not in str(error.value)
    with pytest.raises(ValueError):
        runner.run("validation")
    result = runner.run("search", live=True)
    records = [r for s in result["search"].values() for r in s["proposals"]]
    assert sum(r["origin"] == "live" for r in records) == len(calls) <= 24
    assert sum(r["status"] == "interrupted" for r in records) == 3
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("Unexpected payment"))
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("Unexpected credential read"))
    result = runner.run("validation")
    assert len(result["selection"]["programs"]) == 3
    with pytest.raises(ValueError):
        runner.run("test")
    assert not (root / "test").exists()
    monkeypatch.setattr(register, "publication", lambda _: head)
    monkeypatch.setattr(register, "git", lambda *a: b"")
    runner.run("test")
    assert runner.run("test", audit=True)["selection"] == result["selection"]
