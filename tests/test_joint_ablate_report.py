"""Independent recount of the activated layout sample, field comparisons and export."""

import pytest

from joint import check
from joint.grip import ablate, publish
from search import logs


def fixture(tmp_path):
    lock = {"plan": {"assessment": [11, 12, 13]}}
    training = {
        "data": {
            "screen": [
                {"slot": 0, "grasp": None},
                {"slot": 1, "grasp": dict(ablate.ORIGINAL, rise_mm=80, height10=-8)},
            ],
            "rules": {"double": {"tests": [[1, 770, 1], [0, 550, 1]]}},
        }
    }
    full = {"policy": "f", "outcomes": "WE-"}
    assessment = {
        "layouts": {"11": "a", "12": "b", "13": "c"},
        "data": {"features": [[551, 771], [550, 770], [551, 770]], "policies": {"double": full}},
    }
    plan = {**ablate.registration(), "inputs": {}, "pickup_design": check.digest(lock)}
    cases = [[1, 11, "reach", 1], [3, 13, "volume", 1]]
    rows = {}
    refs = [{"reset": ["a", "i"], "signature": "same"}, {"reset": ["c", "j"], "signature": "same"}]
    original = ablate.subset(full, [0, 2])
    for name in ablate.ORIGINAL:
        edited = name in ("rise_mm", "height10")
        marks = "-W" if edited else "W-"
        row = ablate.subset({"policy": name, "outcomes": marks}, range(2))
        row["win_steps"] = 94
        rows[name] = ablate.comparison(None, cases, training["data"], refs, original, name, row)
    result = {
        "stage": "assessment",
        "previous": check.digest([check.digest(plan), check.digest(assessment)]),
        "layouts": {"11": "a", "13": "c"},
        "assignments": 8,
        "executions": 8,
        "calls": {},
        "data": {"cases": cases, "reference": refs, "full": original, "results": rows},
    }
    logs.write(tmp_path / "registration.json", plan)
    logs.write(tmp_path / "assessment.json", result)
    return lock, training, assessment


def test_recount_and_export(tmp_path, monkeypatch):
    monkeypatch.setattr(ablate, "episode", lambda *_: "same")
    inputs = fixture(tmp_path)
    checked = check.field_check(tmp_path, *inputs)
    a, b = publish.restored_rows(checked, {"outcomes": "--W"})
    assert a["parent"] == "-" and b["parent"] == "W"
    assert a["layout"] == 1 and a["branch"] == "reach" and a["restore_height10"] == "-"
    assert b["layout"] == 3 and b["branch"] == "volume" and b["restore_height10"] == "W"
    assert a["slot"] == b["slot"] == 1
    checked["data"]["results"]["rise_mm"]["branches"]["volume"]["restored"] += 1
    logs.write(tmp_path / "assessment.json", checked)
    with pytest.raises(ValueError, match="pickup field counts"):
        check.field_check(tmp_path, *inputs)


def test_matched_resets_and_unchanged_trajectories(tmp_path, monkeypatch):
    monkeypatch.setattr(ablate, "episode", lambda *_: "same")
    inputs = fixture(tmp_path)

    def fake(*args, frames, signatures):
        frames.update({11: ("a", "i"), 13: ("c", "j")})
        attempts = {}
        for name in ablate.ORIGINAL:
            for s in frames:
                signatures[s, name] = "same"
                win = (s == 11) == (name in ("rear_mm", "ramp"))
                attempts[s, name] = ("W", 94) if win else ("-", 100)
        return attempts

    monkeypatch.setattr(check, "records", fake)
    frames = {11: ("a", "i"), 13: ("c", "j")}
    signatures = {(11, "f"): "same", (13, "f"): "same"}
    record = check.field_check(tmp_path, *inputs, True, frames, signatures)
    frames[11] = ("a", "substituted image")
    with pytest.raises(ValueError, match="pickup field reference"):
        check.field_check(tmp_path, *inputs, True, frames, signatures)
    frames[11] = ("a", "i")
    record["data"]["results"]["rear_mm"]["unchanged_mismatches"] = [3]
    logs.write(tmp_path / "assessment.json", record)
    with pytest.raises(ValueError, match="unchanged pickup mechanics"):
        check.field_check(tmp_path, *inputs, True, frames, signatures)


def test_exploratory_cross_tabulation_uses_parent_from_activated_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(ablate, "episode", lambda *_: "same")
    record = check.field_check(tmp_path, *fixture(tmp_path))
    rows = record["data"]["results"]
    parent = {"policy": "timing", "outcomes": "-WW"}
    with pytest.raises(ValueError, match="only offset and lift"):
        publish.grip_by_lift(record, parent)
    rows["rear_mm"]["changed"], rows["height10"]["changed"] = 2, 0
    rows["rear_mm"]["score"] = ablate.subset({"policy": "b", "outcomes": "WW"}, range(2))
    table = publish.grip_by_lift(record, parent)
    assert table["wins"] == [[1, 2], [1, 1]]
    assert table["patterns"] == {"-W-W": 1, "WWW-": 1}
    assert table["interaction"]["delta"] == -1
    check.check_grip_by_lift(record, parent, table)
    table["wins"][0][0] = 2
    with pytest.raises(ValueError, match="pickup offset and lift"):
        check.check_grip_by_lift(record, parent, table)
