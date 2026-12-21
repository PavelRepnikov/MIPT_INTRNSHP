import io
from types import SimpleNamespace

import pytest

from discovery import runtime, sensors
from evaluator import simulator as sim
from search.resets import MatchedStarts


@pytest.mark.parametrize(
    ("error", "second", "expected", "count"),
    [
        (None, None, "finished", 1),
        ("CandidateExited", EOFError, "exit", 2),
        ("CandidateExited", None, "one_more_reply", 2),
        ("CandidateExited", ValueError, "invalid", 2),
    ],
)
def test_worker_never_scores_an_additional_action(monkeypatch, error, second, expected, count):
    pipe = SimpleNamespace(fileno=lambda: 3)
    episode = SimpleNamespace(actions=[[0] * 7], error_type=error)
    observer = runtime.Witness(SimpleNamespace(stdin=pipe, stdout=pipe), b"source", episode)
    packets = []

    def reply(_reader, _writer, view):
        packets.append(bytes(view))
        if len(packets) == 2 and second:
            raise second
        return [0] * 7

    monkeypatch.setattr(runtime.probes, "packet", reply)
    monkeypatch.setattr(runtime.rollout, "sensor_frame", lambda obs, _: obs)
    for frame in (b"reset", b"after", b"extra"):
        observer.observe(frame)
    assert observer.status == expected and observer.matched == 1
    assert len(packets) == count
    assert packets[0].endswith(b"sourcereset") and packets[1:] == [b"after"][: count - 1]


def test_results_cannot_claim_extra_commands():
    case = {"id": "test", "steps": 8}
    row = {
        **case,
        "matched": 8,
        "status": "exit",
        "returncode": 137,
        "wall_s": 12,
        "child_cpu_s": 10,
    }
    cases = [(None, None, case)]
    runtime.verify(cases, [row])
    for change in ({"matched": 9}, {"child_cpu_s": float("nan")}, {"id": "other"}):
        with pytest.raises(ValueError):
            runtime.verify(cases, [{**row, **change}])


def test_cpu_samples_retain_worker_startup_and_monotonic_user_plus_system_ticks():
    stream = io.BytesIO(b"555 (test name) S 1 1 2 3 4 5 6 7 8 9 10 5 100 200")
    assert runtime.ticks(stream) == runtime.ticks(stream) == 15
    job = {"id": "test", "steps": 2}
    row = {
        **job,
        "status": "exit",
        "matched": 1,
        "returncode": 137,
        "wall_s": 1,
        "child_cpu_s": 0.001,
        "ticks": [10, 12],
        "ticks_per_s": 100,
    }
    cases = [(None, None, job)]
    runtime.verify(cases, [row], sample=True)
    for fields in ({"ticks": [12, 10]}, {"ticks": [10]}, {"ticks_per_s": 0}):
        with pytest.raises(ValueError):
            runtime.verify(cases, [{**row, **fields}], sample=True)


@pytest.mark.sim
def test_disposable_worker_handles_eof_after_all_matching_commands(tmp_path):
    env = sim.make_env(sim.TOOLHANG, False)
    try:
        source = b"def act(obs): return [0.] * 7"
        saved = sensors.evaluate(MatchedStarts(env, tmp_path), source, 17, steps=3)
        row = runtime.replay(env, tmp_path, source, saved, sample=True)
        assert row["status"] == "finished"
        assert row["matched"] == 3 and row["returncode"] == 0
        assert 0 < row["child_cpu_s"] < 10
        assert row["ticks_per_s"] > 0 and len(row["ticks"]) == 4
        assert 0 < row["ticks"][0] <= row["ticks"][-1]
    finally:
        env.close()
