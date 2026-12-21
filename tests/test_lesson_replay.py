"""The verification sets are derived from the committed scores, never from their reruns."""

import lzma

import pytest

from lessons import replay


def example(i, stage, v=0, **updates):
    return {
        "repeat": 1,
        "task": "peg",
        "stage": stage,
        "version": f"peg-report-05.{v}",
        "arm": "report",
        "seed": 2026,
        "index": 0,
        "steps": 10,
        "record": f"{i:064x}",
        "policy": "candidate:" + f"{v:064x}",
        "outcome": "truncated",
        **updates,
    }


def test_replay_sets_are_fixed_without_counting_shared_test_twice():
    rows = [
        example(0, "test"),
        example(0, "test", arm="lesson"),
        example(1, "fork"),
        example(2, "fork", 1),
        example(3, "fork", 2),
        example(4, "validation", 2, outcome="success"),
        example(5, "validation", 1, outcome="policy_error"),
        example(6, "validation", 1, repeat=2),
        example(7, "test", repeat=2, outcome="interrupted", record=""),
    ]
    cited = {(1, "peg-report-05")}
    physical, missing = replay.schedule(rows, cited, "physics")
    assert len(physical) == 7 and missing == 1
    controller, missing = replay.schedule(rows, cited, "policy")
    assert [int(j["record"], 16) for j in controller] == [0, 1, 2, 4, 5]
    assert controller[0]["primary"] == "report lesson" and missing == 1
    assert sum(j["paired"] for j in controller) == 3
    with pytest.raises(ValueError):
        replay.schedule(rows + [example(0, "test", steps=9)], cited, "physics")
    with pytest.raises(ValueError):
        replay.schedule(rows + [example(0, "test")], cited, "policy")
    with pytest.raises(ValueError):
        replay.schedule([example(7, "test", record="../../pretend")], cited, "policy")


def test_closed_loop_blob_is_bounded_and_round_trips():
    raw = {"cases": {"demo": {"elapsed_s": 1}}, "timing": {"running": False, "active_s": 3.1}}
    replay.timer_ok(raw["timing"])
    blob = replay.compress(raw)
    assert replay.decode(blob) == raw
    for extra in (blob + b"junk", blob[:-8], blob + lzma.compress(b"attack")):
        with pytest.raises((ValueError, lzma.LZMAError)):
            replay.decode(extra)
    with pytest.raises(ValueError):
        replay.timer_ok({"running": True, "active_s": 1})
    with pytest.raises(ValueError):
        replay.compress({"path": "/home/secret"})


def test_program_report_keeps_test_receipt_separate_from_test_counts(tmp_path):
    digest = "f" * 64
    raw = {"cases": {}, "timing": {"running": False, "active_s": 1.0}}
    report, table = replay.policy_report(tmp_path, [], {"test": digest}, replay.compress(raw))
    assert report["test"] == digest
    assert report["primary"]["records"] == 0 and table == b""
