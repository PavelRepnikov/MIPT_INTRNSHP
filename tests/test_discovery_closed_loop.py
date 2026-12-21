from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest

from discovery import closed_loop as loop
from discovery import collect
from discovery import design as d
from search import logs


def test_predeclared_union_and_inputs():
    jobs = loop.schedule()
    assert len({j["record"] for j in jobs}) == 1062
    primary = [j for j in jobs if j["primary"]]
    assert len(primary) == 1024
    assert sum(j["outcome"] == "policy_error" for j in primary) == 2
    assert sum(j["outcome"] == "success" for j in primary) == 24
    assert sum(j["outcome"] == "success" for j in jobs) == 62
    assert all(j["primary"] or j["outcome"] == "success" for j in jobs)
    assert sum(j["steps"] for j in jobs) == 605777
    sample = {**primary[0], "assignment": "local"}
    with pytest.raises(ValueError, match="recorded program"):
        loop.select([{**sample, "record": "../overlap"}])
    with pytest.raises(ValueError, match="shared assignment"):
        loop.select([sample, {**sample, "seed": sample["seed"] + 1}])


def test_matching_motion_can_have_a_new_clock_frame_capture_and_no_training_probe():
    saved = {
        "notes": {"events": [[0, 1]]},
        "policy": "fixed",
        "capture": {"rounded_channels": 1},
        "episode": {
            "actions": [[1.0], [1.0]],
            "state_hashes": ["zero", "a", "b"],
            "outcome": "truncated",
            "policy_s": 0.1,
            "elapsed_s": 1.0,
            "milestones": {"event": 1},
        },
    }
    repeat = deepcopy(saved)
    repeat["notes"] = None
    repeat["capture"]["rounded_channels"] = 0
    repeat["episode"].update(elapsed_s=2.0, policy_s=0.07)
    detail = loop.compress(saved, repeat)
    assert "new" not in detail
    assert loop.reconstruct(saved, detail) == repeat
    assert detail["digest"] == logs.digest(repeat)
    for k, v in [
        ("actions", [[1.0], [0.999999]]),
        ("actions", [[1.0]]),
        ("state_hashes", ["zero", "a", "changed"]),
        ("milestones", {"event": 2}),
        ("outcome", "policy_error"),
    ]:
        other = deepcopy(repeat)
        other["episode"][k] = v
        raw = loop.compress(saved, other)
        assert raw["new"] == other and loop.reconstruct(saved, raw) == other
    for k in ("actions", "state_hashes"):
        seq = saved["episode"][k]
        assert loop.first(seq, seq) is None
        assert loop.first(seq, seq[:-1]) == len(seq) - 1
    assert loop.first(["a"], ["b"]) == 0
    with pytest.raises(ValueError, match="observer"):
        loop.compress(saved, saved)


def test_no_resampling_when_a_repeat_differs_and_pause_preserves_it(tmp_path, monkeypatch):
    done = []
    pause = tmp_path / "PAUSE"

    def compute(root, job, source, dest, tag):
        done.append(job["record"])
        logs.write(dest, {"context": tag, "case": {"new": "different"}})
        if len(done) == 1:
            pause.touch()

    monkeypatch.setattr(
        loop, "ProcessPoolExecutor", lambda **kw: ThreadPoolExecutor(max_workers=kw["max_workers"])
    )
    monkeypatch.setattr(loop, "execute", compute)
    monkeypatch.setattr(loop.export, "rebuild", lambda *_args, **_kw: ("test", b"sample"))
    jobs = [
        {
            "task": next(iter(d.TASKS)),
            "record": ch * 64,
            "index": i,
            "version": "test",
            "policy": loop.sandbox.identifier(b"sample"),
        }
        for i, ch in enumerate("abc")
    ]
    args = (tmp_path, tmp_path, jobs, {"input": 1}, 1)
    with pytest.raises(collect.Paused):
        loop.run(*args)
    assert done == ["a" * 64]
    pause.rename(tmp_path / "resumed")
    actual = loop.run(*args)
    assert len(actual["cases"]) == 3
    assert loop.run(*args)["cases"] == actual["cases"]
    assert done == [t["record"] for t in jobs]
    with pytest.raises(ValueError, match="same inputs"):
        loop.run(tmp_path, tmp_path, jobs, {"input": 2}, 1)
