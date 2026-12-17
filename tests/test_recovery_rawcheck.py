import pytest

from recovery import rawcheck as raw
from search import logs
from study.ledger import Journal


def test_reconstruct_provider_reservation_and_order(tmp_path):
    previous = logs.digest(["prior", "revision"])
    path = tmp_path / "test"
    journal = Journal(path, previous)
    request = {"input": "source"}
    reply = {"output": "sample"}
    key = logs.digest(request)
    journal.fixed(path / "request.json", request)
    journal.attempt(path / "response.json", key, lambda: reply, lost={"interrupted": True})
    journal.program(path / "program.py", b"data only")
    sealed = journal.finish({"inputs": 1})
    ordered = [("request.json", None), ("response.json", key), ("program.py", None)]
    hashes = {
        "request.json": raw.digest(request),
        "response.json": raw.digest(reply),
        "program.py": raw.sha(b"data only"),
    }
    assert raw.chain(previous, ordered, hashes.copy())["head"] == sealed["head"]
    assert raw.chain(previous, list(reversed(ordered)), hashes.copy())["head"] != sealed["head"]
    with pytest.raises(ValueError):
        raw.chain(previous, ordered[:-1], hashes)


def test_validate_native_success_and_milestone():
    obj = {
        "episode": {
            "task": raw.TASK,
            "seed": 5,
            "outcome": "success",
            "actions": [[1] * 7],
            "state_hashes": ["A", "B"],
            "layout_hash": "l",
            "reset_sensor_hash": "h",
            "milestones": {"grasped": 1},
        },
        "success": True,
        "policy": "P",
        "fault": {},
    }
    row = {
        "raw": "5.json",
        "scene": "5",
        "steps": "1",
        "policy": "P",
        "outcome": "success",
        "arm_steps": "1",
        "grasped": "1",
        "lifted": "",
        "near": "",
        "entered": "",
        "exception": "",
        "line": "",
    }
    layout = {"layout": "l", "sensor": "h"}
    raw.trace(row, obj, layout)
    with pytest.raises(ValueError, match="grasped"):
        raw.trace({**row, "grasped": ""}, obj, layout)
    with pytest.raises(ValueError, match="episode"):
        raw.trace(row, {**obj, "success": False}, layout)


def test_check_refuses_corrupt_receipt(tmp_path):
    path = tmp_path / "survey.json"
    logs.write(path, {"stage": "survey"})
    data = path.read_bytes()
    assert raw.record(data) == {"stage": "survey"}
    with pytest.raises(ValueError, match="checksum"):
        raw.record(data.replace(b"survey", b"altered"))
