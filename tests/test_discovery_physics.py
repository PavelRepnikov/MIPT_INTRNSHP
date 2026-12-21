from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from discovery import collect, physics
from search import logs


def test_empty_choice_and_shared_execution_are_counted_separately():
    absent = {"stage": "test", "unavailable": "True", "record": ""}
    original = {
        "stage": "test",
        "assignment": "local",
        "record": "b" * 64,
        "task": "hang",
        "seed": "23",
        "policy": "candidate:a",
        "steps": "351",
        "outcome": "policy_error",
    }
    duplicate = {**original, "assignment": "prefix"}
    assert len(physics.distinct([original, duplicate, absent])) == 1
    for extra in (
        {**original, "steps": "353"},
        {**absent, "stage": "validation"},
        {**original, "record": "../data"},
    ):
        with pytest.raises(ValueError):
            physics.distinct([original, extra])


def test_checkpoint_only_reuses_verified_actions_and_drains_an_active_job(tmp_path, monkeypatch):
    done = []
    paused = tmp_path / "PAUSE"

    def compute(root, job):
        done.append(job)
        if len(done) == 1:
            paused.touch()
        return job["record"]

    monkeypatch.setattr(
        physics,
        "ProcessPoolExecutor",
        lambda **opts: ThreadPoolExecutor(max_workers=opts["max_workers"]),
    )
    monkeypatch.setattr(physics, "replay", compute)
    tasks = [{"record": ch * 64} for ch in "abc"]
    args = (tmp_path, tmp_path, tasks, "peg", 1, SimpleNamespace(checkpoint=lambda: None))
    with pytest.raises(collect.Paused):
        physics.run_group(*args, "source")
    assert done == tasks[:1]
    paused.rename(tmp_path / "resumed")
    physics.run_group(*args, "source")
    physics.run_group(*args, "source")
    assert done == tasks
    with pytest.raises(ValueError, match="checkpoint"):
        physics.run_group(*args, "other")
    logs.write(tmp_path / ("b" * 64 + ".json"), {"context": "source", "verified": tasks[2]})
    with pytest.raises(ValueError, match="checkpoint"):
        physics.run_group(*args, "source")


def test_failed_replay_is_never_certified(tmp_path, monkeypatch):
    monkeypatch.setattr(
        physics, "ProcessPoolExecutor", lambda **_: ThreadPoolExecutor(max_workers=1)
    )
    monkeypatch.setattr(physics, "replay", lambda *_: "different")
    task = {"record": "f" * 64}
    with pytest.raises(RuntimeError, match="Replay failure"):
        physics.run_group(tmp_path, tmp_path, [task], "hang", 1, None, "project")
    assert not list(tmp_path.iterdir())
