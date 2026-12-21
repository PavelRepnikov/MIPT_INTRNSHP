from collections import Counter

import pytest

from discovery import design as d
from discovery import execution, probes, remeasure
from tests.test_discovery_program import Sensors


@pytest.mark.parametrize("mismatch", [False, True])
def test_probe_and_independent_measurement_must_both_match(monkeypatch, mismatch):
    raw, valid = execution.instrument(
        "def act(obs):\n    robot.landmarks(obs,'piece')\n    return [0.0]*7\n", 0
    )
    obs, _ = Sensors().reset(1, {"reconfigure": True})
    if mismatch:
        monkeypatch.setattr(
            remeasure.estimates, "availability", lambda *_: {"pose": True, "target": True}
        )
    with probes.worker(d.TASKS["kits"], raw + remeasure.OBSERVER) as worker:
        observer = remeasure.Witness(worker, valid)
        observer.observe(obs)
        observer.observe(obs)
        assert observer.finish([[0] * 7]) == (
            {"status": "unverified"}
            if mismatch
            else {"status": "matched", "lines": [3], "calls": [[0, False, False]]}
        )
        assert observer.finish([[1] * 7]) == {"status": "diverged"}


def test_full_coverage_and_no_unregistered_trials():
    pairs = list(remeasure.schedule())
    assert len(pairs) == 38
    assert len({j["record"] for j, *_ in pairs}) == 38
    assert Counter(j["primary"] for j, *_ in pairs) == {"local": 19, "transfer": 19}
    assert sorted(Counter(j["seed"] for j, *_ in pairs).values()) == [2] * 19
    assert {j["version"] for j, *_ in pairs} == set(remeasure.RETURNS)


def test_field_protocol_rejects_an_extra_call_or_wrong_line():
    packet = [1, 255, 77 / 32, 1, -1, 0, 0, 0]
    assert remeasure.decode(packet, 1, [77]) == (77, [1, True, False])
    assert remeasure.decode(packet, 2, [77]) is None
    assert remeasure.decode(packet, 1, [76, 78]) is None
    for p, t in [(2, 2), (1, 0), (-1, 1)]:
        assert remeasure.decode([*packet[:3], p, t, 0, 0, 0], 1, [77]) is None


def test_new_estimate_does_not_imply_approach_or_completion():
    job = {
        "index": 8,
        "seed": 16,
        "primary": "transfer",
        "version": "kits-prefix-04.0",
        "record": "x",
        "steps": 4,
        "outcome": "truncated",
    }
    ep = {"milestones": {"lifted": 4}}
    signal = {
        "status": "matched",
        "lines": [77, 77, 104, 111],
        "calls": [[0, True, False], [1, False, False], [2, True, True]],
    }

    def inspect(row):
        return remeasure.analyze(job, ep, row, [77, 104, 111])

    r = inspect(signal)
    assert r["first_target"] == 3 and r["transition"] and r["initial_missing"]
    lost = inspect({"status": "unavailable"})
    assert lost["first_target"] is None and lost["calls"] is None
    unaligned = inspect({**signal, "lines": [77, 111, 104, 111]})
    assert unaligned["first_target"] == 3 and not unaligned["transition"]
    assert remeasure.summary([r, lost, unaligned])["transfer"] == {
        "n": 3,
        "initial_missing": 2,
        "verified": 2,
        "new_target": 2,
        "approach": 1,
        "then_lifted": 1,
        "then_succeeded": 0,
    }
    for calls in ([[1, True, True], [1, True, False]], [[4, True, False]], [[0, False, True]]):
        with pytest.raises(ValueError):
            inspect({**signal, "calls": calls})
    with pytest.raises(ValueError):
        inspect({**signal, "status": "diverged"})
