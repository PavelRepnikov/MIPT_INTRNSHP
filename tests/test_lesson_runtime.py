import pytest

from lessons import runtime


def attempt(i, problem=None, **extra):
    return {
        "repeat": 1,
        "task": "assembly",
        "stage": "fork",
        "version": "assembly-report-05.1",
        "index": i,
        "seed": i,
        "record": f"{i:064x}",
        "policy": "candidate:" + "f" * 64,
        "steps": 2,
        "outcome": "policy_error" if problem else "truncated",
        "policy_seconds": 10.1 if problem else 8.3,
        "worker_error": problem,
        **extra,
    }


def test_choose_one_per_version_and_category():
    items = [
        attempt(4),
        attempt(5, "CandidateExited"),
        attempt(0, "CandidateException"),
        attempt(3, "CandidateExited"),
        attempt(2),
        attempt(6, version="assembly-report-05.2"),
    ]
    jobs = list(runtime.choose(items))
    assert [(j["index"], j["group"]) for j in jobs] == [
        (2, "completed"),
        (3, "lost"),
        (6, "completed"),
    ]
    with pytest.raises(ValueError):
        list(runtime.choose([attempt(0, stage="test")]))
    with pytest.raises(ValueError):
        list(runtime.choose([attempt(0, task="peg")]))


def test_last_successful_cpu_tick_excludes_non_exits_and_unmatched_replies():
    jobs = list(runtime.choose([attempt(3, "CandidateExited"), attempt(0)]))
    cases = [(None, None, job) for job in jobs]
    raw = {"child_cpu_s": 0.0, "wall_s": 10.2, "returncode": 137, "ticks_per_s": 100}
    rows = [
        {**raw, **jobs[0], "status": "exit", "matched": 1, "ticks": [1, 990]},
        {**raw, **jobs[1], "status": "finished", "matched": 2, "ticks": [1, 630, 993]},
    ]
    summary = runtime.compare(cases, rows)
    assert summary["lost"]["exits_near_limit"] == 1
    assert summary["completed"]["exits_near_limit"] == 0
    rows[0]["ticks"][-1] = 989
    assert runtime.compare(cases, rows)["lost"]["exits_near_limit"] == 0
    rows[0].update(status="one_more_reply", matched=2, ticks=[1, 352, 991, 996])
    assert runtime.compare(cases, rows)["lost"]["exits_near_limit"] == 0
    rows[0]["ticks"].pop()
    with pytest.raises(ValueError):
        runtime.compare(cases, rows)
