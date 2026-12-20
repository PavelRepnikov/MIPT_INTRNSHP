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


@pytest.mark.sim
def test_disposable_worker_handles_eof_after_all_matching_commands(tmp_path):
    env = sim.make_env(sim.TOOLHANG, False)
    try:
        source = b"def act(obs): return [0.] * 7"
        saved = sensors.evaluate(MatchedStarts(env, tmp_path), source, 17, steps=3)
        row = runtime.replay(env, tmp_path, source, saved)
        assert row["status"] == "finished"
        assert row["matched"] == 3 and row["returncode"] == 0
        assert 0 < row["child_cpu_s"] < 10
    finally:
        env.close()
