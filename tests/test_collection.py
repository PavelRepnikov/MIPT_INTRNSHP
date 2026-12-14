"""Scheduling consumes the same journal once, even across a coordinator interruption."""

from concurrent.futures import Future

import pytest

from collection import pool, verify
from evaluator import sandbox
from search import logs
from study import design, rehearsal
from study.ledger import Journal
from study.rollouts import LOST

SOURCE = b"development stub"
JOB = next(design.jobs(rehearsal.plan()))
POLICY = sandbox.identifier(SOURCE)


@pytest.fixture()
def executor(monkeypatch):
    attempted = []

    class Local:
        def __init__(self, *, max_workers, mp_context):
            assert max_workers == 8
            assert mp_context.get_start_method() == "spawn"

        def submit(self, func, stage, settings, job, source, scene, search, folder, token):
            assert func == pool._execute and job == JOB and source == SOURCE and not search
            attempted.append(scene)
            result = {"episode": scene, "policy": POLICY}
            logs.write(folder / f"{scene}.json", {"batch": token, "record": result})
            future = Future()
            future.set_result(logs.digest(result))
            return future

        def shutdown(self, wait):
            assert wait

    def check(self, task, scene, policy, result, search):
        assert task == JOB.task and policy == POLICY and not search
        assert result == {"episode": scene, "policy": POLICY}

    monkeypatch.setattr(pool, "ProcessPoolExecutor", Local)
    monkeypatch.setattr(pool.SceneTrials, "_check", check)
    return attempted


def trial(root, scenes, pause=None):
    journal = Journal(root / "test", "prior")
    trials = pool.SceneTrials(journal, {}, pause)
    trials.scenes = tuple(scenes)
    return trials


def one(trials, scene, source=SOURCE):
    return trials.one(trials.journal.path / JOB.key, JOB, scene, source, search=False)


def test_multiple_batches_and_sealed_read_only(tmp_path, executor):
    scenes = range(19)
    t = trial(tmp_path, scenes)
    for scene in scenes:
        assert one(t, scene)["episode"] == scene
        assert len(executor) == min(19, 8 * (scene // 8 + 1))
    seal = t.journal.finish({})
    t.close()
    r = trial(tmp_path, scenes)
    for scene in scenes:
        assert one(r, scene)["episode"] == scene
    assert executor == list(scenes)
    assert r.journal.finish({}) == seal


def test_recover_after_first_serial_commit(tmp_path, executor):
    scenes = [20, 21]

    def stop():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        one(trial(tmp_path, scenes, stop), 20)
    assert executor == scenes
    r = trial(tmp_path, scenes)
    for scene in scenes:
        assert one(r, scene)["episode"] == scene
    assert executor == scenes
    r.journal.finish({})
    r.close()
    logs.write(tmp_path / "manifest.json", {"identity": {"plan": rehearsal.plan()}})
    logs.write(tmp_path / "test" / JOB.key / "panel.json", {"policy": POLICY})
    counts = verify.verify(tmp_path, "test")
    assert counts["confirmed"] == 2 and counts["complete"] == 1
    logs.write(tmp_path / "test" / JOB.key / "21.json", {"episode": 20, "policy": POLICY})
    with pytest.raises(ValueError, match="Unmatched dispatch"):
        verify.verify(tmp_path, "test")


def reserve(root):
    path = root / "test" / JOB.key
    t = trial(root, [20, 21])
    assert t.journal._intent(path / "20.json", logs.digest([JOB.key, 20, POLICY, False]))
    return t.dispatch / JOB.key / "batch-000"


def test_recover_between_reservations(tmp_path, executor):
    reserve(tmp_path)
    r = trial(tmp_path, [20, 21])
    with pytest.raises(ValueError, match="Different pending"):
        one(r, 20, b"different policy")
    assert not executor
    assert one(r, 20) is None
    assert one(r, 21)["episode"] == 21
    assert r.counts["lost_attempts"] == 1 and executor == [21]


def test_interrupted_batch_cannot_rerun(tmp_path, executor):
    folder = reserve(tmp_path)
    folder.mkdir(parents=True)
    batch = {
        "path": JOB.key,
        "stage": "test",
        "key": JOB.key,
        "policy": POLICY,
        "search": False,
        "scenes": [20, 21],
    }
    meta = {"batch": batch, "skip_first": False}
    logs.write(folder / "intent.json", meta)
    result = {"episode": 21, "policy": POLICY}
    logs.write(folder / "21.json", {"batch": logs.digest(meta), "record": result})
    r = trial(tmp_path, [20, 21])
    assert one(r, 20) is None
    assert one(r, 21) == result
    assert not executor
    assert pool.staged(folder, batch, 20) == LOST
    with pytest.raises(ValueError, match="Different concurrent"):
        pool.staged(folder, {**batch, "scenes": [20, 22]}, 20)
    logs.write(folder / "21.json", {"batch": "wrong", "record": result})
    with pytest.raises(ValueError, match="Unbound"):
        pool.staged(folder, batch, 21)


def test_scheduler_is_bound_and_missing_completed_results_fail(tmp_path, executor):
    t = trial(tmp_path, [20, 21])
    one(t, 20)
    assert executor == [20, 21]
    folder = t.dispatch / JOB.key / "batch-000"
    (folder / "21.json").rename(tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        one(t, 21)
    assert executor == [20, 21]
    logs.write(t.dispatch / "implementation.json", {"width": 4})
    with pytest.raises(ValueError, match="different scheduler"):
        trial(tmp_path, [20, 21])
