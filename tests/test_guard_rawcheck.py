import pytest

from collection import pool
from guard import rawcheck
from guard.sourcecheck import digest


def test_serial_ledger_uses_actual_call_order_and_no_second_charge_for_guard():
    calls = [
        {"slot": 5, "round": 2, "arm": "focused", "request": "a", "origin": "live"},
        {"slot": 5, "round": 2, "arm": "open", "request": "b", "origin": "live"},
    ]
    failed = [{"policy": None, "outcome": "unavailable", "scene": 12}]
    available = [{"policy": "proposal", "outcome": "interrupted", "scene": 12}]
    seq = {(5, "focused2"): failed, (5, "open2"): available, (5, "wrapped2"): failed}
    result = list(rawcheck.order("repairs", {"calls": calls}, seq))
    prefix = rawcheck.TASK + "/0005/"
    assert [(k.removeprefix(prefix), v) for k, v in result] == [
        ("focused2/request.json", None),
        ("focused2/response.json", "a"),
        ("focused2/decision.json", None),
        ("open2/request.json", None),
        ("open2/response.json", "b"),
        ("open2/program.py", None),
        ("open2/12.json", digest([prefix + "open2", 12, "proposal", True])),
        ("open2/decision.json", None),
        ("wrapped2/decision.json", None),
    ]


def example():
    job = rawcheck.job(5, "open2")
    path = job + "/batch-000/"
    intent = {
        "batch": {
            "key": job,
            "path": job,
            "scenes": [12, 13],
            "policy": "policy",
            "stage": "repairs",
            "search": True,
        },
        "skip_first": False,
    }
    stamps = [digest("first"), digest("second")]
    entries = {
        "implementation.json": pool.implementation(),
        path + "intent.json": intent,
        path + "complete.json": {
            "batch": digest(intent),
            "seconds": 0.5,
            "results": {"12": stamps[0], "13": stamps[1]},
        },
        path + "12.json": {"batch": digest(intent), "stamp": stamps[0]},
        path + "13.json": {"batch": digest(intent), "stamp": stamps[1]},
    }
    rows = {(5, "open2"): [{"scene": 12, "policy": "policy"}, {"scene": 13, "policy": "policy"}]}
    received = {f"{job}/12.json": stamps[0], f"{job}/13.json": stamps[1]}
    return entries, rows, received, job, path


def test_worker_results_are_matched_one_by_one_and_bound_to_the_batch():
    totals = {"batches": 1, "complete": 1, "seconds": 0.5, "confirmed": 2}
    entries, rows, received, job, path = example()
    rawcheck.dispatch(entries, "repairs", rows, received, totals)
    assert entries == received == {}
    entries, rows, received, job, path = example()
    entries[path + "13.json"]["batch"] = digest("different")
    with pytest.raises(ValueError, match="worker checksum"):
        rawcheck.dispatch(entries, "repairs", rows, received, totals)
    entries, rows, received, job, path = example()
    received[f"{job}/13.json"] = digest("different")
    with pytest.raises(ValueError, match="worker versus serial"):
        rawcheck.dispatch(entries, "repairs", rows, received, totals)


def test_partial_worker_batches_retain_the_discarded_cost():
    entries, rows, received, job, path = example()
    entries.pop(path + "complete.json")
    entries.pop(path + "12.json")
    received = {job + "/12.json": digest(rawcheck.LOST)}
    rawcheck.dispatch(
        entries, "repairs", rows, received, {"batches": 1, "partial": 1, "lost": 1, "discarded": 1}
    )
