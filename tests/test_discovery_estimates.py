import pytest

from discovery import estimates


@pytest.mark.parametrize(
    "task,inputs,complete",
    [
        ("peg", [None], False),
        ("kits", [{"pose": 0, "target": None}], False),
        ("kits", [{"pose": 0, "target": 0}], True),
        ("assembly", [{"pose": 0}, {"pose": 1, "target": 0}], True),
        ("assembly", [{"pose": 0, "target": 0}, {"pose": 1}], True),
        ("assembly", [{"pose": 0, "target": 0}, None], False),
        ("hang", [{"pose": 1}, {"pose": 1, "target": 0}], False),
        ("hang", [{"pose": 0, "target": 0}, {"pose": 1}], True),
    ],
)
def test_presence_depends_only_on_the_planned_public_outputs(monkeypatch, task, inputs, complete):
    obj = dict(zip(estimates.SUBJECTS[task], inputs, strict=True))
    monkeypatch.setattr(estimates.vision, "landmarks", lambda obs, name: obj.pop(name))
    r = estimates.availability(task, object())
    assert r["complete"] is complete and not obj
    if len(inputs) == 1:
        assert r["pose_2"] is r["target_2"] is None


def test_a_failure_to_measure_is_distinct_from_a_worker_failure_and_success():
    fields = {"phase": "test", "pose": True, "pose_2": None, "target_2": None}
    rows = [
        dict(**fields, target=False, complete=False, local="success", transfer="policy_error"),
        dict(**fields, target=True, complete=True, local="policy_timeout", transfer="truncated"),
    ]
    table = estimates.coverage(rows)
    assert table["n"] == table["pose"] == 2 and "pose_2" not in table
    assert table["target"] == table["complete"] == 1
    assert table["incomplete"]["local"] == {"wins": 1, "faults": 0}
    assert table["incomplete"]["transfer"] == {"wins": 0, "faults": 1}
    assert table["present"]["local"]["faults"] == 1
    assert table["present"]["transfer"]["faults"] == 0
    assert "present" not in estimates.coverage([{**rows[0], "phase": "train"}])


def test_common_actions_are_separate_from_sensor_returns_and_the_missing_reply():
    def case(name, actions):
        ep = {"seed": estimates.SCENE[3], "outcome": "policy_error", "actions": actions}
        return ({"pose": True, "target": False}, name, {"result": {"episode": ep}})

    records = {"local": case("a", [[1], [2]]), "transfer": case("b", [[1], [2], [3]])}
    bits = {
        "local": {"pose": "111", "target": "010"},
        "transfer": {"pose": "1000", "target": "0001"},
    }
    out = estimates.discrepancy(records, bits)
    assert out["overlap"] == out["common_action_prefix"] == 2
    assert out["programs"]["transfer"]["frames"] == 4
    assert out["programs"]["transfer"]["target"] == out["programs"]["transfer"]["pose"] == 1
    records["local"] = case("a", [[1], [4]])
    assert estimates.discrepancy(records, bits)["common_action_prefix"] == 1
    for changed in ("101", "11111", "0111", "1201", [1, 1, 1, 1]):
        with pytest.raises(ValueError, match="frames"):
            estimates.discrepancy(
                records, {**bits, "transfer": {"pose": changed, "target": "0001"}}
            )
    with pytest.raises(ValueError, match="both original"):
        estimates.discrepancy(records, {"local": bits["local"]})
