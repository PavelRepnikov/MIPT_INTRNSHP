"""Exercise the actual Git admission checks in a disposable local repository."""

import json
import subprocess
import sys

import pytest

from benchmarks import deepseek
from evaluator import simulator as sim
from search import engine, logs
from study import __main__ as cli
from study import design, register, rehearsal


def test_registration_commit_must_precede_selection_and_cannot_be_substituted(
    tmp_path, monkeypatch
):
    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                tmp_path,
                "-c",
                "user.name=Study test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            text=True,
        ).strip()

    def save(message):
        git("add", "--", "study")
        git("commit", "-qm", message)
        return git("rev-parse", "HEAD")

    git("init", "-q")
    folder = tmp_path / "study"
    folder.mkdir()
    lock = folder / "registration.json"
    selection = folder / "selection.json"
    monkeypatch.setattr(register, "PROJECT", tmp_path)
    monkeypatch.setattr(register, "LOCK", lock)
    monkeypatch.setattr(register, "SELECTION", selection)
    logs.write(lock, {"inputs": 1})
    with pytest.raises(ValueError, match="Commit"):
        register.publication(lock)
    assert save("freeze") == register.publication(lock)
    receipt = {"programs": [10, 20]}
    logs.write(selection, receipt)
    with pytest.raises(ValueError, match="Commit"):
        register.check_selection(receipt)
    assert save("select") == register.check_selection(receipt)
    changed = {"programs": [10, 21]}
    logs.write(selection, changed)
    with pytest.raises(ValueError, match="different"):
        register.check_selection(receipt)
    with pytest.raises(ValueError, match="changed"):
        register.check_selection(changed)
    save("replace")
    with pytest.raises(ValueError, match="changed"):
        register.check_selection(changed)


def test_registered_founder_digests_and_every_fresh_request(tmp_path):
    plan = design.main_plan()
    frozen = register._prompts(plan)
    for job in design.jobs(plan):
        expected = frozen[job.task]
        for slot in range(job.founders):
            history = [{"slot": i + 1, "status": "invalid"} for i in range(slot)]
            request = engine._request(tmp_path, job, history)
            assert request["operation"] == "initialize"
            assert (
                logs.digest(request["body"])
                == expected["initial_request_sha256"][(job.seed + slot) % 3]
            )
            assert len(json.dumps(request["body"]).encode()) <= design.MAX_BYTES
    assert {job.task for job in design.jobs(plan)} == set(design.TASKS)
    assert all(frozen[t]["settings"]["model"] == "deepseek-flash" for t in design.TASKS)


def test_cli_plan_and_gate_have_no_live_default(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("A planning command tried to open a live resource")

    monkeypatch.setattr(deepseek, "token", forbidden)
    monkeypatch.setattr(sim, "make_env", forbidden)
    monkeypatch.setattr(sys, "argv", ["study", "plan"])
    cli.main()
    assert json.loads(capsys.readouterr().out) == design.main_plan()["budget"]
    monkeypatch.setattr(sys, "argv", ["study", "search"])
    with pytest.raises(SystemExit):
        cli.main()
    demo = rehearsal.plan()
    assert demo["budget"]["live_call_cap"] == 0 and demo["budget"]["episodes"] == 265
    for task, panels in demo["panels"].items():
        flat = [s for p in panels.values() for s in p]
        assert len(flat) == len(set(flat)) and max(flat) < 128
        assert set(flat).isdisjoint(
            s for group in design.main_plan()["panels"][task].values() for s in group
        )


def test_verify_rebuilds_every_material_and_schedule_without_a_simulator(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A registration check tried to use a model or simulator")

    monkeypatch.setattr(deepseek, "token", forbidden)
    monkeypatch.setattr(sim, "make_env", forbidden)
    monkeypatch.setattr(register, "LOCK", tmp_path / "lock.json")
    data = register.registration("candidate", "2026-12-14", {"gpu_driver": ["fixture"]})
    logs.write(register.LOCK, data)
    assert register.verify() == data
    assert {"study/README.md", "docs/PROTOCOL.md", "study/planning/power.csv", "uv.lock"} <= set(
        data["sources"]
    )
    for field in ("sources", "hardware", "plan", "decisions", "prompts"):
        assert data[field]
    data["plan"]["groups"][0]["order"].reverse()
    logs.write(register.LOCK, data)
    with pytest.raises(ValueError, match="frozen"):
        register.verify()
    data["plan"]["groups"][0]["order"].reverse()
    data["sources"]["docs/PROTOCOL.md"] = "rewritten"
    logs.write(register.LOCK, data)
    with pytest.raises(ValueError, match="frozen"):
        register.verify()
