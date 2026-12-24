"""Independent, read-only peg measurement diagnostics."""

import pytest

from contrast import refit_run, refits, signals
from discovery import probes
from evaluator import simulator as sim
from tests.test_discovery_program import Sensors

MEASURE = """def act(obs):
    robot.landmarks(obs, 'peg')
    for _ in range(2):
        result = robot.track_peg(obs, np.eye(4), np.array([0.1, 0.02, 0.02]))
        if result is not None:
            return [0] * 7
    trace(255,1,1)
    return [1]*7
"""


def test_count_actual_returns_in_worker_only():
    obs, _ = Sensors().reset(1, {"reconfigure": True})
    with probes.worker(sim.PEG, refit_run.instrument(signals.bind(MEASURE, 0))) as worker:
        for _ in range(3):
            worker.observe(obs)
        events = refit_run.unpack(worker.finish([[1] * 7] * 2))
        with pytest.raises(ValueError, match="shadow commands"):
            refit_run.unpack(worker.finish([[0] * 7] * 2))
    assert events == [[s, 221, 0, 0] for s in (0, 0, 1, 1)]


def read(events, flags=(2, 4, 12)):
    trial = {
        "unit": "a",
        "stage": "test",
        "version": "C.2",
        "index": "4",
        "record": "a",
        "steps": str(len(flags)),
        "effect_at": "2",
    }
    trace = {
        "status": "matched",
        "changes": [[i, f"{x << 108:030x}"] for i, x in enumerate(flags)],
    }
    return list(refits.calls(trial, trace, events))


def test_order_equality_and_mixed_availability():
    records = read(
        [[1, 221 + 512 * 15, 642, 59], [2, 230 + 512 * 12, 432, 117], [2, 260 + 512 * 13, 793, 552]]
    )
    assert [r["same_half"] for r in records] == [1, 1, 1]
    assert [r["same_pose"] for r in records] == [1, 0, 0]
    assert [r["same_center"] for r in records] == [1, 0, 1]
    assert [r["first_pose"] for r in records] == [0, 0, 0]
    assert [r["call"] for r in records] == [1, 1, 2]
    summary = refits.summarize(records)
    assert summary["episodes"] == summary["with_pose"] == 1
    assert summary["calls"] == 3 and summary["at_L"] == {"pose": 1, "extent": 1}


@pytest.mark.parametrize(
    "event",
    (
        [0, 221, 532, 100],
        [0, 221, 0, 3],
        [0, 220, 532, 10],
        [0, 260, 532, 400],
        [0, 221 + 512, 10, 1],
        [0, 221 + 4096, 10, 1],
        [1, 221, 532, 1],
        [0, 221.1, 10, 1],
    ),
)
def test_no_unjustified_reason_or_missing_return(event):
    with pytest.raises(ValueError):
        read([event], (4,))


def test_same_step_detection_is_not_assumed():
    rows = read([[0, 221, 532, 4], [1, 221 + 4096, 632, 3]], (6, 4))
    assert rows[0]["same_pose"] is None
    assert rows[1]["first_pose"] == 0 and rows[1]["same_pose"] == 0
    with pytest.raises(ValueError, match="same center"):
        read([[1, 221 + 512 * 10, 407, 10]], (2, 4))


def test_truncated_and_imprecise_packets_cannot_pass():
    for event in ([0, 253, 1, 0, 0, 0, 0, 1], [0, 253, 1, 0, 0], [0, 253, 0.00021, 0, 0, 0, 0, 0]):
        with pytest.raises(ValueError):
            refit_run.unpack({"status": "matched", "events": [event]})


def test_compare_excludes_wall_time_but_keeps_all_measurements():
    import json

    from contrast import check

    def packet(seconds, step=0):
        payload = {
            "binding": 1,
            "data": {"trial": {"events": [step], "seconds": seconds}},
            "timing": {"active_s": seconds + 1, "running": False},
        }
        raw = json.dumps({**payload, "checksum": check.digest(payload)}).encode()
        return refit_run.comparable(raw)

    assert packet(1) == packet(2)
    assert packet(1) != packet(2, step=1)
