"""Tests for the diagnostic fixed before physical discovery trials."""

import pytest

from discovery import progress, view


def artificial():
    proposal = {
        "id": "hang-local-07",
        "leader": "hang-prefix-04.1",
        "task": "hang",
        "arm": "local",
        "turn": "7",
        "versions": "3",
    }
    trials = []
    for stage, size in (("fork", 6), ("validation", 16)):
        for version in (-1, 0, 1, 2):
            name = proposal["leader"] if version < 0 else proposal["id"] + f".{version}"
            threshold = [2, 4, 0, 4][version + 1] if stage == "fork" else [3, 5, 6, 3][version + 1]
            for i in range(size):
                flags = "tool_lifted=6 frame_grasped=4"
                if i < threshold:
                    flags += " frame_lifted=21"
                trials.append(
                    {
                        "task": "hang",
                        "stage": "prefix" if version < 0 and stage == "fork" else stage,
                        "version": name,
                        "index": str(i),
                        "seed": str(size * 10 + i),
                        "milestones": flags,
                        "outcome": "truncated",
                    }
                )
    return proposal, trials


def test_compares_each_version_on_matched_starts_including_a_cross_stage_leader():
    p, samples = artificial()
    rows = progress.analyze([p], reversed(samples))
    assert len(rows) == 3 and all(r["focus"] for r in rows)
    assert [r["lifted_direction"] for r in rows] == ["same", "reversed", "tie"]
    assert rows[0]["train_lifted_gains"] == 2 and rows[1]["train_lifted_losses"] == 2
    assert progress.summary(rows, "grasped")["flat"] == 3
    assert progress.summary(rows, "lifted") == {
        "total": 3,
        "focus": 3,
        "flat": 0,
        "more": 2,
        "fewer": 1,
        "more_same": 1,
        "more_tie": 1,
        "more_reversed": 0,
        "fewer_same": 0,
        "fewer_tie": 0,
        "fewer_reversed": 1,
    }


def test_focus_is_independent_of_validation_and_test():
    p, samples = artificial()
    samples.append({"stage": "test"})
    samples[-2]["outcome"] = "policy_error"
    samples[-3]["outcome"] = "success"
    rows = progress.analyze([p], samples)
    assert all(r["focus"] for r in rows)
    assert rows[-1]["validation_success_gains"] == 1
    assert rows[-1]["validation_proposal_faults"] == 1
    for status in ("invalid_action", "policy_error", "policy_timeout", "success", "interrupted"):
        samples[6]["outcome"] = status
        assert [r["focus"] for r in progress.analyze([p], samples)] == [False, True, True]
        samples[0]["outcome"] = status
        assert not any(r["focus"] for r in progress.analyze([p], samples))
        samples[0]["outcome"] = "terminated"


def test_reject_damaged_or_unpaired_evidence():
    p, samples = artificial()
    for bad in [samples[:-1], samples + samples[:1]]:
        with pytest.raises(ValueError):
            progress.analyze([p], bad)
    samples[3]["seed"] = "5000"
    with pytest.raises(ValueError, match="starts"):
        progress.analyze([p], samples)


def test_diagnostics_are_kept_separate_from_prompt_rows(monkeypatch):
    p, samples = artificial()
    monkeypatch.setattr(view.results, "programs", lambda record: [p])
    samples[3].update(policy_seconds="10.038952", worker_error="CandidateExited")
    samples.append(
        {"task": "hang", "stage": "test", "assignment": "transfer", "milestones": "frame_near=12"}
    )
    samples.append(
        {
            "task": "hang",
            "stage": "test",
            "assignment": "prefix",
            "milestones": "frame_near=8 frame_grasped=18",
        }
    )
    values = view.diagnostics({}, samples)
    assert values["runtime"] == {
        p["leader"]: {"3": {"seconds": 10.038952, "worker": "CandidateExited"}}
    }
    assert values["events"]["hang"]["frame_near"] == {"prefix": 1, "local": 0, "transfer": 1}
    assert values["events"]["hang"]["frame_grasped"] == {"prefix": 1, "local": 0, "transfer": 0}
    assert values["tied"]["hang-local-07.2"]["train_lifted_gains"] == 2
    flags = values["steps"]["hang-local-07.0"]["0"]
    assert list(flags.items()) == [("frame_grasped", 4), ("tool_lifted", 6), ("frame_lifted", 21)]
    with pytest.raises(ValueError, match="unique progress observation"):
        view.diagnostics({}, samples + samples[:1])
