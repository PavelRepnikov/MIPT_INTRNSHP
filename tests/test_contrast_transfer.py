"""Independent score arithmetic and simultaneous object evidence."""

import pytest

from contrast import transfer


def trial():
    return {
        "unit": "case",
        "steps": "3",
        "version": "C.1",
        "stage": "validation",
        "index": "1",
        "record": "n",
        "task": "assembly",
        "H": "1",
        "hold": "2",
        "arm": "standard",
        "fault": "0",
        "lift": "0",
        "second_lift": "1",
        "run": "1",
        "status": "matched",
    }


def test_same_observation_matters_and_control_programs_are_excluded():
    row = trial()
    insert, cap = 1 << 2, 1 << 6
    measured = transfer.holds(row, bytes([0, cap, 0]))
    assert (
        measured["eligible"] == 1 and measured["second_at_H"] == 1 and measured["first_at_H"] == 0
    )
    assert transfer.holds(row, bytes([cap, 0, cap]))["second_at_H"] == 0
    detail = transfer.holds({**row, "task": "peg"}, bytes([0, insert]))
    assert detail["first_at_H"] == 1 and detail["second_at_H"] is None
    assert transfer.holds({**row, "stage": "test"}, b"") is None
    assert transfer.holds({**row, "arm": "anchor"}, b"") is None
    with pytest.raises(ValueError):
        transfer.holds({**row, "hold": "0"}, bytes([cap]))


def test_comparison_sign_and_equal_group_weight():
    scores = transfer.average(
        [
            {"base": 0.2, "event": 0.4, **{f"control{i}": 0.1 for i in range(17)}},
            {"base": 0.6, "event": 0.2, **{f"control{i}": 0.3 for i in range(17)}},
        ]
    )
    record = {
        "base": "0.4",
        "event": "0.3",
        "control": "0.2",
        "base_minus_event": "0.1",
        "control_minus_event": "-0.1",
    }
    transfer.verify_risks(record, scores, "control0")
    with pytest.raises(ValueError, match="Brier"):
        transfer.verify_risks({**record, "control_minus_event": "0.1"}, scores, "control0")


def test_separate_check_rejects_duplicate_and_absent_probabilities():
    t = trial()
    valid = {**t, "source": "peg", **{k: "0.5" for k in transfer.METRICS}}
    with pytest.raises(ValueError, match="complete validation"):
        transfer.evaluate([t], [valid], [], [])
    with pytest.raises(ValueError, match="coverage"):
        transfer.evaluate([t], [valid, valid], [], [])
    with pytest.raises(ValueError, match="probabilities"):
        transfer.evaluate([t], [{**valid, "event": "nan"}], [], [])


@pytest.mark.parametrize(
    ("effect", "kind", "time"), [("1", "L+", 10), ("0", "L0", 11), ("", "R", 1)]
)
def test_two_fits_describe_the_same_validation_movement(effect, kind, time):
    t = {
        **trial(),
        "case": "7",
        "turn": "2",
        "steps": "20",
        "effect": effect,
        "run_at": "1",
        "effect_at": "10" if effect == "1" else "",
    }
    other = 5 + int(transfer.check.digest([2026122401, "case/validation", 2, 1]), 16) % 6
    prediction = {
        "record": "n",
        "kind": kind,
        "time": str(time),
        "observations": str(3 if time == 10 else 2),
        "control_time": str(other),
        "base": "0.2",
        "event": "0.8",
        "control0": "0.6",
    }
    a = {**prediction, "source": "peg"}
    b = {**prediction, "source": "assembly", "base": "0.1"}
    (probe,) = transfer.paired_predictions([t], [b, a])
    assert (probe["case"], probe["v"], probe["i"]) == (7, "C.1", 1)
    assert probe["fit"] == {"assembly": [0.1, 0.6, 0.8], "peg": [0.2, 0.6, 0.8]}
    with pytest.raises(ValueError, match="two training"):
        transfer.paired_predictions([t], [a])
    with pytest.raises(ValueError, match="same measurement"):
        transfer.paired_predictions([t], [a, {**b, "time": "12"}])
    for changed in ({"control_time": "2"}, {"time": "0"}, {"observations": "0"}):
        with pytest.raises(ValueError):
            transfer.paired_predictions([t], [{**a, **changed}, {**b, **changed}])
    with pytest.raises(ValueError, match="outside eligible validation"):
        transfer.paired_predictions([{**t, "stage": "test"}], [a, b])
