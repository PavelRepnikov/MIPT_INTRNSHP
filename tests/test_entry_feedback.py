import json
from copy import deepcopy

import pytest

from report import entry_feedback as sensor
from report import feedback_check as audit
from search import logs


def measurement(change, tick=55):
    return sensor.Entry(tick, "measured", (8, -3), (8 + change, -5))


def panel():
    return [
        measurement(99),
        measurement(1),
        measurement(4),
        measurement(3),
        sensor.Entry(None, "no_command"),
        sensor.Entry(38, "occluded"),
        sensor.Entry(32, "no_grip"),
        sensor.Entry(42, "missing_opening"),
    ]


def test_constant_excludes_current_and_skips_missing_instead_of_imputing_zero():
    data = panel()
    predicted = sensor.predict(data)
    assert predicted[0] == {"other": 3, "rigid": (8, -3), "constant": (11, -5), "wrist": (107, -5)}
    assert predicted[1]["constant"] == (12, -5)
    assert predicted[4:] == [None] * 4
    data[0] = measurement(-90)
    assert sensor.predict(data)[0]["constant"] == predicted[0]["constant"]
    assert sensor.predict(data)[1]["constant"] != predicted[1]["constant"]
    data[1:4] = [data[6]] * 3
    assert sensor.predict(data) == [None] * 8


def test_private_references_never_change_prompt_or_predictions():
    sample = {
        "entry": 34,
        "reason": "measured",
        "rigid": {"offset": [10, -2]},
        "wrist": {"offset": [3, -1]},
        "reference": {"offset": [0, 0]},
        "elapsed_s": 0.1,
    }
    records = [deepcopy(sample) for _ in range(8)]

    def emit():
        entries = [audit.public(r) for r in records]
        return sensor.text(entries), sensor.predict(entries)

    a, old = emit()
    scores = audit.compare(records, old)
    assert "[34 -7.0 +1.0]" in a
    for v in records:
        v.update(
            reference={"offset": [300, 500]},
            seed=111111,
            layout=99999,
            success=True,
            elapsed_s=1e9,
            action="junk",
            diagnosis={"reason": "private"},
        )
        for k in ("wrist", "rigid"):
            v[k]["world"] = ["forbidden"] * 3
    b, new = emit()
    assert a == b and old == new
    assert scores != audit.compare(records, new)
    assert not any(bad in b for bad in ("forbidden", "private", "junk", "99999", "111111"))


@pytest.mark.parametrize(
    "args",
    [
        (100, "measured", (1, 2), (2, 3)),
        (False, "occluded"),
        (None, "measured", (1, 2), (2, 3)),
        (30, "measured", (1, float("nan")), (2, 3)),
        (0, "measured", (1, 2), ("3", "4")),
        (1, "no_command"),
        (8, "no_grip", (1, 2), None),
        (1, "invented reason"),
        (1, "measured", (1, 2), (3, 4, 5)),
        (1, "measured", (True, 2), (1, 3)),
    ],
)
def test_untrusted_or_missing_data_cannot_be_formatted_as_a_measurement(args):
    with pytest.raises(ValueError):
        sensor.Entry(*args)


def test_added_text_keeps_original_body_and_correct_byte_count(tmp_path):
    body = {
        "messages": [
            {"role": "system", "content": "fixed"},
            {"role": "user", "content": "first\n\nparent π\n\nReturn " + sensor.SIGNATURE},
        ],
        "max_tokens": 4096,
        "model": "fixture",
        "temperature": 0.5,
    }
    request = {
        "body": body,
        "slot": 4,
        "parent": 3,
        "operation": "mutate",
        "edit": {"allowed": "place", "anchor": 3},
    }
    row = {
        "slot": 4,
        "anchor": 3,
        "request_bytes": audit.charge(body),
        "request_sha256": logs.digest(request),
    }
    base = deepcopy(body)
    other = sensor.prototype(body, panel())
    assert base == body and base != other
    assert other["messages"][1]["content"].endswith("Return " + sensor.SIGNATURE)
    assert all(
        v in other["messages"][1]["content"]
        for v in ("[55 +99.0 -2.0]", "[- no_command]", "[38 occluded]")
    )
    extra = len(json.dumps("\n\n" + sensor.text(panel())).encode()) - 2
    path = tmp_path / "request.json"
    logs.write(path, request)
    before = path.read_bytes()
    audit.check_request(path, row, panel(), extra)
    assert path.read_bytes() == before
    with pytest.raises(ValueError, match="byte|offline"):
        audit.check_request(path, row, panel(), extra + 1)
    body["messages"][1]["content"] += " changed"
    with pytest.raises(ValueError, match="placement mutation"):
        sensor.prototype(body, panel())
    with pytest.raises(ValueError, match="eight"):
        sensor.text(panel()[:-1])


def test_equal_search_estimate_averages_parents_then_searches():
    def case(job, anchor, x):
        return {
            "job": job,
            "anchor": anchor,
            "scene": 1,
            "constant": x,
            "wrist": 2,
            "rigid": 4,
            "improvement": x - 2,
        }

    # Search A has unequal numbers of measurements between its parents.
    cases = [case("A", 1, 9), case("A", 2, 3), case("A", 2, 3), case("B", 1, 0)]
    summary, jobs = audit.aggregate(cases, [1, 2])
    assert jobs[0]["constant"] == 6 and jobs[1]["constant"] == 0
    assert summary["equal_weight"]["constant"] == 3
    assert summary["overall"]["smaller"] == 3
    assert summary["constant_better_searches"] == 1
    assert summary["layouts"][1]["pairs"] == 0
