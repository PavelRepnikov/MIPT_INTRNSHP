"""Independent, simulator-free tests for the portable replay verifier."""

import hashlib
import json

import pytest

from wrist import audit_replays as audit


def test_constant_excludes_the_current_start_and_unmeasured_neighbours():
    # The estimate is 3 mm to the right and 4 mm high. Only the current wrist
    # measurement would exactly remove the bias.
    row = {
        "scene": "0",
        "reason": "measured",
        "rigid_y_mm": "6",
        "rigid_z_mm": "7",
        "actual_y_mm": "3",
        "actual_z_mm": "3",
        "delta_y_mm": "-3",
        "delta_z_mm": "-4",
        "rigid_mm": "5",
        "wrist_mm": "0",
        "size_mm": "5",
        "constant_mm": "4",
    }
    neighbour = {**row, "scene": "1", "delta_z_mm": "0"}
    missing = {"reason": "occluded", "scene": "2"}
    peers = [row, neighbour, missing]
    audit.error(row, peers)
    with pytest.raises(ValueError, match="tip error constant"):
        audit.error({**row, "constant_mm": "2"}, peers)
    with pytest.raises(ValueError, match="tip error wrist"):
        audit.error({**row, "delta_z_mm": "4"}, peers)
    audit.error({**row, "constant_mm": ""}, [row, missing])
    with pytest.raises(ValueError, match="single-scene"):
        audit.error(row, [row])


def counts(reserved, n):
    return {
        "executions_reserved": reserved,
        "executions_completed": reserved,
        "actions": 100 * reserved,
        "comparisons": n,
        "classifications": {"exact": n} if n else {},
        "native_changed": 0,
        "unique_native_changed": 0,
        "original_only_wins": 0,
        "repeat_only_wins": 0,
    }


def test_one_rerun_checks_two_repeated_leaders_and_cannot_change_across_references():
    expected = {p: ("validation", "m", "15", "truncated", "100") for p in ("a", "b")}
    key = hashlib.sha256(
        json.dumps(["validation", audit.TASK, "m", 15], separators=(",", ":")).encode()
    ).hexdigest()
    a = {
        "stage": "validation",
        "original": "a",
        "policy": "m",
        "scene": "15",
        "key": key,
        "original_identity": "same",
        "fresh_identity": "same",
        "first": "True",
        "before": "truncated",
        "after": "truncated",
        "before_steps": "100",
        "after_steps": "100",
        "native_changed": "False",
        "classification": "exact",
    }
    b = {**a, "original": "b", "first": "False"}
    info = {
        "reruns": counts(1, 2),
        "stages": {"search": counts(0, 0), "validation": counts(1, 2), "test": counts(0, 0)},
    }
    audit.comparisons([a, b], expected, info)
    with pytest.raises(ValueError, match="conflicting rerun"):
        audit.comparisons([a, {**b, "after": "success"}], expected, info)
    with pytest.raises(ValueError, match="replay census"):
        audit.comparisons([a, a], expected, info)
    with pytest.raises(ValueError, match="replay multiplicity"):
        audit.comparisons([a, {**b, "first": "True"}], expected, info)
    with pytest.raises(ValueError, match="success change"):
        audit.comparisons([a, {**b, "native_changed": "True"}], expected, info)
    with pytest.raises(ValueError, match="replay classification"):
        audit.comparisons([a, {**b, "classification": "runtime"}], expected, info)
