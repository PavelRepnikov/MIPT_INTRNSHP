"""Audit provenance and equal treatment of failed program reruns."""

from copy import deepcopy

import pytest

from evaluator import simulator as sim
from search import logs
from wrist import repeat, reproduce


def execution(cost=True):
    row = {
        "policy": "abc",
        "episode": {
            "task": sim.PEG,
            "seed": 3,
            "elapsed_s": 1.0,
            "policy_s": 0.1,
            "actions": [[0.0]],
            "state_hashes": ["before", "after"],
            "outcome": "truncated",
        },
        "capture": {"rounded_channels": 0},
        "success": False,
    }
    if cost:
        row["cost"] = {"geometry_s": 0.5, "reading": [1.0]}
    return row


@pytest.mark.parametrize("cost", [True, False])
def test_compress_only_varying_nonphysical_fields(cost):
    original = execution(cost)
    new = deepcopy(original)
    new["capture"]["rounded_channels"] = 1
    new["episode"]["elapsed_s"] += 0.5
    new["episode"]["policy_s"] += 0.1
    if cost:
        new["cost"]["geometry_s"] = 0.7
    delta = repeat.pack(original, new)
    assert "record" not in delta and repeat.restore(original, delta) == new
    assert original == execution(cost)
    delta["clock"]["elapsed_s"] += 1
    with pytest.raises(ValueError, match="reconstructed execution"):
        repeat.restore(original, delta)
    delta["clock"]["actions"] = []
    with pytest.raises(ValueError, match="clock fields"):
        repeat.restore(original, delta)


def test_different_action_or_diagnostic_keeps_full_record():
    original = execution()
    for change in (True, False):
        new = deepcopy(original)
        if change:
            new["episode"]["actions"][0] = [1.0]
        else:
            new["cost"]["reading"] = [5.0]
        item = repeat.pack(original, new)
        assert item["record"] == new and repeat.restore(original, item) == new
        with pytest.raises(ValueError, match="original episode"):
            repeat.restore(new, item)


def test_use_another_layout_of_same_program_for_constant_baseline():
    row = {
        "job": "a",
        "slot": 1,
        "scene": 2,
        "reason": "measured",
        "rigid_y_mm": 1.2,
        "rigid_z_mm": 2.0,
        "actual_y_mm": 2.2,
        "actual_z_mm": -1.0,
        "delta_y_mm": 99,
        "delta_z_mm": 99,
        "rigid_mm": 3.16,
        "wrist_mm": 140,
    }
    rows = [
        row,
        {**row, "scene": 3, "delta_y_mm": 1, "delta_z_mm": -3},
        {**row, "scene": 4, "reason": "occluded"},
        {**row, "job": "b"},
        {**row, "slot": 2},
    ]
    reproduce.calibrate(rows)
    assert rows[0]["constant_mm"] == 0
    assert rows[1]["constant_mm"] > 100
    assert all(r["constant_mm"] is None for r in rows[2:])
    summary = reproduce.calibration(rows)
    assert summary["constant_better_than_rigid"] == 1 and summary["comparable"] == 2
    assert reproduce.calibration([])["median"]["wrist_mm"] is None


def test_record_one_attempt_for_identical_episodes_and_do_not_retry_a_gap(tmp_path):
    files = (tmp_path / "1.json", tmp_path / "2.json")
    record = execution(False)
    for path in files:
        logs.write(path, record)
    case = repeat.Case("test", sim.PEG, "abc", 3, files, tmp_path / "unused", False, False)
    key = case.key()
    packet = repeat.pack(record, record)
    result = reproduce.comparisons(list(reproduce.check_run(key, case, packet, tmp_path)))
    assert result["executions_completed"] == 1 and result["comparisons"] == 2
    assert result["classifications"] == {"exact": 2} and result["actions"] == 1
    item = tmp_path / "pending.json"
    logs.write(item, {"pending": key})
    assert repeat.execute(case, key, item) == "existing"
    lost = reproduce.comparisons(list(reproduce.check_run(key, case, logs.read(item), tmp_path)))
    assert lost["executions_reserved"] == 1 and lost["executions_completed"] == 0
    assert lost["classifications"] == {"missing": 2} and lost["native_changed"] == 0


def test_replay_packet_archive_rejects_missing_or_extra_files(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    logs.write(cache / "k.json", {"record": "valid"})
    out = tmp_path / "saved.json.xz"
    with pytest.raises(ValueError, match="Incomplete"):
        reproduce.packets({"k": 1, "j": 1}, out, cache)
    data = reproduce.packets({"k": 1}, out, cache)
    assert data == reproduce.packets({"k": 1}, out)
    with pytest.raises(ValueError, match="Unexpected replay set"):
        reproduce.packets({"other": 1}, out)
