"""The diagnostic channel never drives the robot or sees hidden state."""

import lzma

import pytest

from discovery import probes, program
from retention import replay, visibility
from tests.test_discovery_program import Sensors


def test_last_trace_overwrite_and_shadow_priority():
    text = """def act(obs):
    trace(255,1)
    trace(1,2)
    return [0]*7
"""
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})

    def logs(suffix):
        with probes.worker(env.spec.id, program.bind(text, 0) + suffix) as proc:
            proc.observe(obs)
            proc.observe(obs)
            return proc.finish([[0] * 7])

    old = logs(b"")
    new = logs(visibility.CHANNEL)
    assert old["status"] == new["status"] == "matched"
    assert old["events"][0][1:3] == [1, 2]
    assert new["events"][0][1:3] == [255, 1]
    job = {"stage": "fork", "arm": "hold", "steps": 1}
    row = visibility.compare(job, old, new)
    assert row["recovered"] == row["new_steps"] == row["dedicated_flag"] == 1
    assert row["different"] == row["first_new"] == 0 and row["flag"] is None
    assert visibility.compare(job, None, new)["recovered"] == 0
    assert visibility.compare(job, dict(old, status="unavailable", events=[]), new)["paired"] == 0
    assert not visibility.eligible(dict(job, arm="anchor"))
    with pytest.raises(ValueError, match="diagnostic timing"):
        visibility.compare(dict(job, stage="test"), old, new)


def test_geometry_needs_same_instant():
    job = {
        "stage": "test",
        "unit": "foo",
        "case": 1,
        "task": "peg",
        "repeat": 1,
        "arm": "anchor",
        "index": 1,
        "seed": 987,
        "version": "A.0",
        "record": "fake",
        "outcome": "truncated",
        "steps": 3,
        "milestones": "lifted=2",
    }
    margins = [[0.0, 0.005, 0.0], [0.001, 0.0, 0.0], [-0.001, -0.001, 0.001]]
    detail = replay.geometry(job, margins)
    assert detail["all_lateral"] == 2
    assert detail["all_deep"] == 1 and detail["after_deep"] == 3
    assert detail["all_success"] is None and detail["after_depth_mm"] == 1.0
    detail = replay.geometry(dict(job, outcome="success"), margins[:-1] + [[0.0, 0.0, 0.0]])
    assert detail["all_success"] == detail["after_success"] == 3


def test_replay_stream_requires_exact_record_order(tmp_path):
    path = tmp_path / "runs.xz"
    with lzma.open(path, "wt") as stream:
        stream.write('["x",{"states":3}]\n')
    jobs = [{"record": "x"}]
    assert list(replay.items(path, jobs)) == [(jobs[0], {"states": 3})]
    with pytest.raises(ValueError, match="order"):
        list(replay.items(path, [{"record": "y"}]))
    with pytest.raises(ValueError, match="line"):
        list(replay.items(path, jobs * 2))
