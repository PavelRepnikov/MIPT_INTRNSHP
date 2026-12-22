"""The verification sets are derived from the committed scores, never from their reruns."""

import lzma

import pytest

from lessons import check, replay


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
    written = [{k: str(v) for k, v in job.items()} for job in rows]
    assert check.replay_sets(written, cited, "physics") == (physical, 1)
    assert check.replay_sets(written, cited, "policy") == (controller, 1)
    panels = check.coverage(controller)
    assert panels["test/peg"]["test_assignments"] == 2
    assert panels["test/peg"]["records"] == 1
    assert panels["validation/peg"]["states"] == 22
    with pytest.raises(ValueError):
        replay.schedule(rows + [example(0, "test", steps=9)], cited, "physics")
    with pytest.raises(ValueError):
        replay.schedule(rows + [example(0, "test")], cited, "policy")
    with pytest.raises(ValueError):
        replay.schedule([example(7, "test", record="../../pretend")], cited, "policy")


def test_offline_counter_tracks_success_and_exact_repeat_separately():
    first = example(1, "test", outcome="success")
    miss = example(2, "fork")
    jobs, _ = replay.schedule([first, miss], {(1, "peg-report-05")}, "policy")
    rows = [
        {
            **{k: str(v) for k, v in job.items()},
            "match": "True",
            "differences": "",
            "repeat_steps": "10",
            "repeat_outcome": job["outcome"],
            "same_success": "True",
            "rounded_channels": "0",
            "first_action_difference": "",
            "first_state_difference": "",
        }
        for job in jobs
    ]
    rows[1].update(
        match="False", differences="actions", first_action_difference="6", rounded_channels="1"
    )
    report = check.program_replays(jobs, rows)
    assert report["all"]["matched"] == 1 and report["all"]["same_success"] == 2
    assert report["primary"]["records"] == report["wins"]["records"] == 1
    assert report["paired"]["rounded_resets"] == 1
    assert report["paired"]["matched"] == 0
    with pytest.raises(ValueError, match="original replay job"):
        check.program_replays(jobs, rows[::-1])
    rows[0]["repeat_outcome"] = "policy_error"
    with pytest.raises(ValueError, match="reported agreement"):
        check.program_replays(jobs, rows)
    rows[0]["same_success"] = "False"
    with pytest.raises(ValueError, match="exact rerun"):
        check.program_replays(jobs, rows)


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


def test_first_change_can_be_a_missing_suffix_in_either_direction():
    first = example(2, "test", steps=8, outcome="policy_error")
    case = {
        **{k: str(v) for k, v in first.items()},
        "primary": "lesson",
        "match": "False",
        "first_action_difference": "8",
        "first_state_difference": "9",
        "repeat_steps": "10",
        "repeat_outcome": "truncated",
    }
    rows = [
        case,
        {**case, "match": "True"},
        {**case, "steps": "10", "repeat_steps": "8", "primary": "report lesson"},
        {**case, "first_action_difference": "0"},
        {**case, "first_state_difference": "6"},
        {**case, "first_state_difference": "", "first_action_difference": "", "repeat_steps": "8"},
    ]
    changes = list(check.first_changes(rows))
    assert [r["same_prefix"] for r in changes] == [True, True, False, False, False]
    assert changes[1]["arms"] == ["report", "lesson"]
    assert changes[2]["action"] == 0
    assert changes[-1]["state"] is None
    for field in ("first_action_difference", "first_state_difference"):
        for bad in ("", "10", "-1"):
            with pytest.raises(ValueError, match="first recorded difference"):
                list(check.first_changes([{**case, field: bad}]))
