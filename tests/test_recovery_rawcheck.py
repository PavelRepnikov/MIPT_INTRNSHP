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


def test_case_record_and_prefix_cover_every_original_state():
    ep = {
        "task": raw.TASK,
        "seed": 41,
        "outcome": "success",
        "actions": [[1] * 7, [0] * 7],
        "state_hashes": ["a", "b", "c"],
        "layout_hash": "layout",
        "reset_sensor_hash": "public",
    }
    obj = {"episode": ep, "success": True, "policy": "p", "simulator": {}, "fault": {}}
    stamp = raw.digest(obj)
    row = {
        "policy": "p",
        "outcome": "success",
        "scene": "41",
        "record": stamp,
        "layout": "layout",
        "reset": "public",
        "steps": "2",
        "motion": raw.digest([ep["actions"], ep["state_hashes"]]),
        "prefix": raw.digest([ep["actions"][:1], ep["state_hashes"][:2]]),
        "original_steps": 1,
    }
    assert raw.supplementary_trace(row, obj, stamp) == (raw.digest([{}, "layout", "a"]), "public")
    for field in ("policy", "record", "outcome", "reset", "layout", "motion", "prefix"):
        with pytest.raises(ValueError):
            raw.supplementary_trace({**row, field: "different"}, obj, stamp)
    with pytest.raises(ValueError, match="motion prefix"):
        raw.supplementary_trace({**row, "original_steps": 2}, obj, stamp)


def test_restored_frames_are_ordered_before_the_recipient_program_in_transfer():
    job = {"slot": 2, "name": "policy000", "policy": "p", "reason": ""}
    data = {"panels": [[11, 12], [13, 14]], "jobs": [job]}
    rows = [
        {**job, "index": i, "scene": seed, "outcome": "truncated"}
        for i, seed in enumerate([13, 14], 1)
    ]
    ordered, trials, panels = raw.supplementary_schedule("transfer", "screen", {"data": data}, rows)
    program = f"{raw.TASK}/0002/policy000"
    assert ordered[:3] == [
        (f"{raw.TASK}/starts/13.bin", None),
        (f"{raw.TASK}/starts/14.bin", None),
        (program + "/program.py", None),
    ]
    assert [r["scene"] for r in trials.values()] == [13, 14]
    assert panels[program + "/decision.json"]["outcomes"] == ["truncated"] * 2
    with pytest.raises(ValueError, match="start order"):
        raw.supplementary_schedule("transfer", "screen", {"data": data}, rows[::-1])
    rows[0]["scene"] = 11
    with pytest.raises(ValueError, match="transfer validation"):
        raw.supplementary_schedule("transfer", "screen", {"data": data}, rows)
