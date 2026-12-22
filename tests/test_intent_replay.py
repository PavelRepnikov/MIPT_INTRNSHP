import csv
import io
import json

import pytest

from intent import check, measure, replay, settling
from lessons import publish


def trial(arm, id, label, stage="test"):
    return {
        "repeat": 1,
        "task": "peg",
        "stage": stage,
        "index": 0,
        "seed": 322,
        "assignment": arm,
        "arm": arm,
        "policy": "candidate:" + "a" * 64,
        "record": id * 64,
        "version": label,
        "outcome": "truncated",
        "steps": 25,
        "v1_difference": "changed" if label.endswith(".1") else "",
    }


def serialized(items):
    return list(csv.DictReader(io.StringIO(publish.csv_bytes(items).decode())))


def test_all_replays_once_including_single_version_and_failed_comparison():
    trials = [
        trial("record", "a", "peg-prefix-01.0"),
        trial("audit", "a", "peg-prefix-01.0"),
        trial("audit", "b", "peg-audit-03.0", "fork"),
        trial("audit", "c", "peg-audit-03.1", "fork"),
        trial("audit", "d", "peg-audit-03.2", "fork"),
        trial("prefix", "f", "peg-prefix-01.0", "prefix"),
        {**trial("record", "e", "peg-record-04.0", "fork"), "outcome": "interrupted"},
    ]
    jobs, missing = replay.schedule(trials)
    assert len(jobs) == 5 and missing == 1
    assert (jobs, missing) == check.replay_jobs(serialized(trials))
    assert jobs[0]["primary"] == "record audit"
    assert [j["paired"] for j in jobs] == [False, True, True, False, False]
    cases = check.coverage(jobs)
    assert cases["test/peg"]["test_assignments"] == 2
    assert cases["fork/peg"]["states"] == 78
    with pytest.raises(ValueError, match="same episode"):
        replay.schedule(trials + [{**trials[0], "steps": 5}])
    with pytest.raises(ValueError, match="single assignment"):
        replay.schedule(trials + [trials[0]])


def test_full_agreement_and_longer_rollout_do_not_have_the_same_status():
    demo = [trial("record", "a", "peg-prefix-01.0"), trial("audit", "b", "peg-audit-04.0")]
    jobs, _ = replay.schedule(demo)
    rows = serialized(
        [
            {
                **job,
                "differences": "",
                "repeat_outcome": "truncated",
                "repeat_steps": 25,
                "same_success": True,
                "match": True,
                "rounded_channels": 0,
                "first_action_difference": None,
                "first_state_difference": None,
            }
            for job in jobs
        ]
    )
    rows[1].update(
        differences="actions state_hashes",
        match="False",
        repeat_steps="30",
        first_action_difference="25",
        first_state_difference="26",
    )
    stats = check.recount_policy(jobs, rows)
    assert stats["primary"]["matched"] == 1 and stats["all"]["same_success"] == 2
    for name in ("wins", "paired"):
        assert dict(stats[name]) == replay.closed_loop.summary([])
    rows[1]["first_action_difference"] = "26"
    with pytest.raises(ValueError, match="first difference"):
        check.recount_policy(jobs, rows)


def test_repeated_features_handle_missing_and_new_commands():
    episode = trial("record", "b", "peg-record-03.0", "fork")
    original = [episode | {"arm_steps": 0}]
    assert list(replay.repeat_features(original, {})) == original
    new = {
        "hand": [[0, 0, 1, 1], [0, 0, 3, 2]],
        "episode": {"actions": [[1, 0, 0, 0, 0, 0, -1]], "outcome": "success"},
    }
    measured = list(replay.repeat_features(original, {episode["record"]: {"new": new}}))
    assert measured[0]["arm_steps"] == 1 and measured[0]["close_z_mm"] == 1
    new["episode"]["outcome"] = "policy_timeout"
    censored = list(replay.repeat_features(original, {episode["record"]: {"new": new}}))
    assert censored[0]["arm_steps"] is None
    assert original[0]["arm_steps"] == 0


def test_repeated_numeric_summary_recounts_all_occurrences():
    tag = {"repeat": "1", "task": "peg", "id": "peg-audit-03", "panel": "train"}
    ref = {
        **tag,
        "eligible": "0",
        "delta": "",
        "direction": "down",
        "minimum": "2",
        "verdict": "unknown",
    }
    values = [[4, 2]] * 5 + [[5, None]]
    new = {**tag, "verdict": "met", "eligible": "5", "delta": "-2.0", "values": json.dumps(values)}
    counts = check.repeat_predictions([new], [ref])["train"]
    assert counts["same_verdict"] == counts["same_mean"] == 0 and counts["all"] == 1
    new["eligible"] = "4"
    with pytest.raises(ValueError, match="rerun expectation"):
        check.repeat_predictions([new], [ref])


def test_no_stability_examples_without_d2_wins(monkeypatch):
    assert settling.cases([trial("record", "a", "peg-prefix-01.0")]) == []
    monkeypatch.setattr(settling.logs, "read", lambda _: {"fixture": True})
    meta, raw = settling.derive([], [])
    assert raw == b"" and meta["summary"]["replays"] == 0


@pytest.mark.parametrize(
    "values,floor",
    [
        ([[20, 19], [4, 5]], 1),
        ([[8, 4], [12, 8]], 4),
        ([[2, None], [None, 7]], 3),
        ([[0, -1], [0, 0]], 0.5),
    ],
)
def test_primary_and_independent_signal_checks_agree(values, floor):
    verdict = measure.verdict({"direction": "down", "minimum": floor}, values)
    assert (verdict["verdict"], verdict["n"], verdict["mean_v1_minus_v0"]) == check.judgment(
        values, "down", floor
    )
