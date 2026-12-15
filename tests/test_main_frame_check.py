"""A development reset can expose an error. It cannot certify or score a policy."""

from types import SimpleNamespace

import pytest

from evaluator import rollout, sandbox
from evaluator import simulator as sim
from report import frame_check as check


def test_command_is_isolated_and_never_uses_simulator(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Cannot start or score an episode")

    monkeypatch.setattr(sandbox, "run_episode", forbidden)
    frames = check.load_frames(sim.PROCEDURAL)
    good = b"_phase=0\ndef act(obs):return [0.]*7"
    bad = b"_phase=0\ndef act(obs):\n int(robot.landmarks(obs,'piece').get('period',4))\n return [0.]*7"
    assert check.command(sim.PROCEDURAL, good, frames[5][0])["outcome"] == "valid"
    assert check.command(sim.PROCEDURAL, bad, frames[0][0])["outcome"] == "valid"
    assert check.command(sim.PROCEDURAL, bad, frames[5][0]) == {
        "outcome": "policy_error",
        "exception": "TypeError",
        "line": 3,
    }
    assert (
        check.command(sim.PROCEDURAL, b"_phase=0\ndef act(obs):return []", frames[0][0])["outcome"]
        == "invalid_action"
    )
    assert sandbox.run_episode is forbidden


def test_measure_requires_disjoint_public_frames_and_fails_closed():
    job = SimpleNamespace(key="job", task=sim.PEG, scenes=(1200, 1201))
    row = {"slot": 3, "policy": "p"}
    with pytest.raises(ValueError, match="Development frame"):
        check.measure(job, row, b"", {1200: (None, "digest")}, None)
    with pytest.raises(ValueError, match="reordered"):
        check.measure(job, row, b"", {0: (None, "digest")}, iter([]))

    def fail(_):
        raise rollout.EvaluationError("host")

    with pytest.raises(rollout.EvaluationError):
        check._first(SimpleNamespace(observation=None), fail, policy_timeout_s=1)


def test_matching_failure_is_not_proof_of_no_success():
    valid = {"outcome": "valid", "seconds": 0.1}
    fault = {"outcome": "policy_error", "exception": "TypeError", "line": 8, "seconds": 0.1}
    result = {0: valid, 1: valid, 4: fault}
    a = {"outcome": "policy_error", "steps": 0, "fault": fault}
    row = {
        "policy": "p",
        "successes": 1,
        "trials": [{"feedback": a}, {"feedback": {"outcome": "success"}}],
    }
    first, second = check.compare(sim.PEG, row, result)
    assert not first["warn"]
    assert second["warn"] and second["same_site"] and not second["all_error"]
    assert check.summary([second])["search_wins_at_risk"] == 1
    a["steps"] = 2
    assert not list(check.compare(sim.PEG, row, result))[1]["same_site"]
    assert len(list(check.compare(sim.TOOLHANG, row, result))) == 1
