import json

import pytest

from quartet import placement
from quartet.recount import digest
from wrist import capture, tip_note


def example():
    return {
        "actions": [[0.15, 0, 0, 0, 0, 0, 0]] * 6,
        "driver": [capture.PLACE] * 6,
        "public": {"axis": [1, 0, 0], "radius": 4.0, "frames": [[1, [0, 0, 0], [1, 0, 1]]] * 7},
        "reference": {"axis": [1, 0, 0], "radius": 4.0, "tip": [[0, 0, 0]] * 7},
    }


def test_private_measurement_is_separate_from_public_message():
    data = example()
    first, physical = placement.event(data)
    assert first == tip_note.Window("tip", 5, 0)
    assert physical == {5, 6}
    data["reference"]["tip"] = [[50, 0, 0]] * 7
    second, physical = placement.event(data)
    assert first == second and not physical
    assert tip_note.message([second] * 8) == tip_note.message([first] * 8)


def test_every_command_must_be_part_of_placement():
    data = example()
    data["driver"][0] = 0
    warning, physical = placement.event(data)
    assert warning.end == 6 and physical == {6}
    data["driver"][-1] = 0
    warning, physical = placement.event(data)
    assert warning.source == "short" and not physical


def test_opportunity_not_the_same_as_contact_or_success():
    data = example()
    data["reference"]["tip"] = [[0, 0, 0]] + [[7, 0, 0]] * 6
    data["record"] = "case1"
    e = dict.fromkeys(["group", "rep", "job", "slot", "scene", "policy"], "1")
    e.update(
        record="case1",
        entry_tick="0",
        steps="6",
        commands=digest(data["actions"]),
        outcome="success",
        entered="2",
    )
    row, warning = placement.sample(e, data, True)
    assert warning.end == 5
    assert row["first_physical_end"] == 6 and not row["confirmed"]
    e["entry_tick"] = "1"
    with pytest.raises(ValueError, match="commands"):
        placement.sample(e, data, True)


def test_preview_is_unsent_and_counts_bytes_and_oversize():
    note = tip_note.Window("tip", 5, 1.0)
    body = {
        "messages": [
            {"role": "system", "content": "role"},
            {"role": "user", "content": "parent\n\nedit"},
        ]
    }
    request = {"body": body}
    r = dict.fromkeys(
        ["group", "rep", "job", "anchor", "slot", "status", "operation", "selected", "retained"],
        "1",
    )
    r.update(request=digest(request), request_bytes=len(json.dumps(body).encode()))
    preview = placement.proposal(r, [], [note] * 8, 100, request)
    assert preview["message"] and preview["preview_bytes"] > 100 and not preview["fits"]
    assert digest(request) == r["request"]
    none = placement.proposal(r, [], [tip_note.Window("no_flag")] * 8, 10_000, request)
    assert not none["message"] and none["preview_bytes"] == none["original_bytes"]


@pytest.mark.parametrize(
    ("k", "timing"),
    [
        (1, "before_placement"),
        (2, "by_warning"),
        (6, "by_warning"),
        (7, "later"),
        (None, "same"),
        (9, "length_only"),
    ],
)
def test_action_changes_are_one_based_and_length_is_separate(k, timing):
    a = {"record": "a", "scene": "5", "outcome": "truncated"}
    b = {"record": "b", "commands": "present", "outcome": "success"}
    signals = {
        "a": {"first_place": 2, "end": 6, "confirmed": 1},
        "b": {"first_physical_end": None, "entered": 1},
    }
    xs, ys = [0] * 8, [0] * 8
    if k == 9:
        ys.append(1)
    elif k is not None:
        ys[k - 1] = 1
    r = dict.fromkeys(["group", "rep", "job", "anchor", "slot", "status"], "a")
    row = placement.paired(r, a, b, signals, {"a": xs, "b": ys}, None)
    assert row["timing"] == timing
    assert row["gain"] == 1 and not row["loss"]
    assert row["first_change"] == (k if k != 9 else None)
