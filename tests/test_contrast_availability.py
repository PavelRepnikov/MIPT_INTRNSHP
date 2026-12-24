"""The return digest can show missing values without disclosing any private event."""

import json

import pytest

from contrast import availability as api
from tests.test_contrast_telemetry import history


def fixture():
    files, _, _ = history()
    v = files["u/fork/peg/seal.json"]["data"]["rows"]["D"]["versions"][0]
    v["signals"] = [{"self": {"run_at": 0, "effect_at": 1}} for _ in range(6)]
    return files, [
        {
            "unit": "u",
            "stage": "fork",
            "version": "D.0",
            "index": str(i),
            "fault": "0",
            "run_at": "0",
            "effect_at": "1",
            "steps": "3",
            "observer": "matched" if i < 4 else "diverged",
            "episode": f"landmarks=value {value}".strip(),
            "at_R": "landmarks=value",
            "after_R": value or "-",
            "at_L": value or "-",
            "layout": "SECRET",
            "grasp": "SECRET",
            "object_states": "SECRET",
        }
        for i, value in enumerate(["track_peg=None", "track_peg=both", "", ""], 1)
    ]


def project(files, measured):
    return api.project(files, measured, count=lambda r: 10)


def test_projection_and_local_names():
    files, measured = fixture()
    output = project(files, measured)
    block = output["availability"]["by_slot"]["1"]
    assert block == {
        "experiment": "C",
        "landmarks": [["111???", "111???", "---???", "---???"]],
        "track_peg": [["0b-???", "---???", "0b-???", "0b-???"]],
    }
    assert "SECRET" not in json.dumps(output)
    (counts,) = output["availability_cost"]
    assert counts["at_L"] == 3
    assert counts["only_none"] == counts["nonempty"] == counts["no_call"] == 1
    for extra in (
        {"stage": "test"},
        {"stage": "validation"},
        {"version": "C.0"},
        {"unit": "other"},
    ):
        measured.append({**measured[0], **extra, "episode": "SECRET"})
    assert project(files, measured) == output


def test_repeated_layout_misalignment_or_input_injection_rejected():
    files, measured = fixture()
    with pytest.raises(ValueError, match="one record"):
        project(files, [*measured, measured[0]])
    with pytest.raises(ValueError, match="only previous"):
        project(files, measured[1:])
    for name, value in (
        ("effect_at", ""),
        ("at_L", ""),
        ("episode", "height=value"),
        ("at_R", "landmarks=None landmarks=value"),
        ("at_L", "track_peg=SECRET"),
    ):
        with pytest.raises(ValueError):
            project(files, [{**measured[0], name: value}, *measured[1:]])


def test_trigger_on_last_frame_has_no_subsequent_observation():
    row = fixture()[1][0]
    obs = api.scopes(
        {**row, "at_L": "", "effect_at": "", "after_R": "", "steps": "1"},
        {"result": "truncated"},
        {"run_at": 0, "effect_at": None},
    )
    assert obs[1] == {"landmarks": "1"}
    assert obs[2:] == [None, None]


def test_joint_calculation_holds_common_payload_fixed_and_marks_both_limits():
    files, measured = fixture()
    returns = project(files, measured)["availability"]
    maps = {"note": "\nlines\n", "by_slot": {"1": {"experiment": "C", "log": []}}}
    windows = {
        "note": "\nclock\n",
        "by_slot": {
            "1": {
                "event": {"experiment": "C", "rows": [1]},
                "random": {"experiment": "C", "rows": [9]},
            }
        },
    }
    calls = []

    def count(body):
        text = body["messages"][-1]["content"]
        calls.append(text)
        return 25000 if "[9]" in text else 10

    (row,) = api.combined(files, maps, returns, windows, count=count)
    assert (
        row["event_fits"] == 1 and row["random_fits"] == row["usable"] == 0 and row["changed"] == 1
    )
    assert calls[-1].replace("[9]", "[1]") == calls[-2]
    assert calls[-1].index("lines") < calls[-1].index("Return status") < calls[-1].index("clock")
    assert files["u/requests/F/request.json"]["body"]["messages"][-1]["content"] == calls[0]
    maps["by_slot"]["1"]["experiment"] = "D"
    with pytest.raises(ValueError, match="same local history"):
        list(api.combined(files, maps, returns, windows, count=count))
