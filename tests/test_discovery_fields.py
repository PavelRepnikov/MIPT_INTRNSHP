"""Separate verified object and target estimates in future lab prompts."""

from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import contrast, execution, fields, lab, probes, repeats
from discovery import design as d
from search import logs, model
from tests.test_discovery_loop import fixture, generated
from tests.test_discovery_program import Sensors


def test_separate_fields_on_the_same_step_and_limits_on_public_values():
    # Three calls return non-null dictionaries. On the first two, the target is missing.
    item = {
        "status": "matched",
        "stream": [[12, 1, 0, []]] * 3 + [[12, 0, 0, []]],
        "fields": {
            "status": "matched",
            "events": [
                [0, 2, 0, 2, 0, 0, 0, 0],
                [1, 2, 0, 2, 0, 0, 0, 0],
                [2, 2, 0, 4, 0, 0, 0, 0],
                [3, 7, 0, 0, 0, 0, 0, 0],
            ],
        },
        "private": "secret",
    }
    assert fields.public(item) == {
        "piece": {
            "called_steps": 3,
            "first_call_at": 0,
            "last_call_at": 2,
            "pose_steps": 3,
            "first_pose_at": 0,
            "last_pose_at": 2,
            "target_steps": 1,
            "first_target_at": 2,
            "last_target_at": 2,
        }
    }
    both = {
        "status": "matched",
        "stream": [[1, 2, 0, []]],
        "fields": {"status": "matched", "events": [[0, 4, 0, 0, 4, -1, 0, 0]]},
    }
    received = fields.public(both)
    assert received["insert"]["target_steps"] == received["cap"]["called_steps"] == 1
    assert received["cap"]["pose_steps"] == 0 and received["cap"]["first_pose_at"] is None
    for pos, value in (
        (0, 1),
        (1, 3),
        (1, 7),
        (1, 8),
        (3, True),
        (3, -1),
        (3, 19),
        (3, 0),
        (3, 3.2),
    ):
        broken = deepcopy(item)
        broken["fields"]["events"][0][pos] = value
        with pytest.raises(ValueError):
            fields.public(broken)
    changed = deepcopy(item)
    changed["fields"]["status"] = "unavailable"
    with pytest.raises(ValueError):
        fields.public(changed)
    changed["fields"]["events"] = []
    assert fields.public(changed) is None


@pytest.mark.parametrize("change", ["none", "action", "frame", "signal", "cached", "absent"])
def test_worker_and_independent_field_observer_must_agree(monkeypatch, change):
    obs, _ = Sensors().reset(1, {"reconfigure": True})
    text = """def act(obs):
    if 'first' not in mem: mem['first']=obs
    robot.landmarks(obs,'piece')
    return [0.]*7
"""
    if change == "cached":
        text = text.replace("landmarks(obs,", "landmarks(mem['first'],")
    if change == "frame":
        monkeypatch.setattr(fields, "flag", lambda *_: 4)
    if change == "absent":
        text = text.replace("robot.landmarks(obs,'piece')", "pass")
    expected = [[0.0] * 7] * 2
    if change == "action":
        expected[1] = [0.125] * 7
    mask = {"signal": 1, "absent": 0}.get(change, 2)
    signals = {"status": "matched", "stream": [[4, mask, 0, []]] * 2}
    with probes.worker(d.TASKS["kits"], fields.program.bind(text, 0) + fields.OBSERVE) as proc:
        observer = fields.Witness(proc)
        for _ in range(3):
            observer.observe(obs)
        result = observer.finish(expected, signals)
    view = fields.public({**signals, "fields": result})
    if change == "none":
        assert view["piece"]["called_steps"] == 2
        assert view["piece"]["pose_steps"] == view["piece"]["target_steps"] == 0
    elif change == "absent":
        assert view == {}
    else:
        assert view is None and result["events"] == []


@pytest.mark.parametrize("mode", ["local", "contrast"])
def test_field_visibility_is_limited_to_the_shown_experiments_of_one_branch(mode):
    config = lab.Experiment(
        ("peg", "kits"), seed=13, mode=mode, feedback="compare-fields", rounds=5, common=3
    )
    assert config.arms == ("signals", "fields")
    manifest = lab.describe(config)
    assert "fields.py" in manifest["inputs"]
    assert manifest["diagnostic_observers_per_replay"] == 2
    group = repeats.plan(manifest, 2)
    assert group["max_diagnostic_replays"] == config.calls * 3 * 2
    assert group["request_cap"] == config.calls * 2
    rows = {}
    for _, slot in lab.schedule(config):
        before = deepcopy(rows)
        visible = fields.context(slot, rows)
        assert before == rows
        assert slot.show_signals and slot.measure_diagnostics
        assert slot.show_fields == (slot.arm == "fields")
        req = (
            contrast.request(slot, visible) if slot.test_reuse else execution.request(slot, visible)
        )
        text = req["body"]["messages"][-1]["content"]
        assert ("Extra signal audit" in text) == (slot.turn > 2)
        assert ("landmarks_by_name" in text) == (slot.arm == "fields")
        assert "not public" not in text
        for name in rows:
            assert ("field of " + name in text) == (slot.arm == "fields" and name in req["shown"])
        row = fixture(slot)
        row.update(
            execution={"layout": 0},
            signals={"0": {"vision": {}}},
            fields={"0": {"piece": "field of " + slot.name}},
            diagnostics={"private": "not public"},
        )
        rows[slot.name] = row
    with pytest.raises(ValueError):
        lab.Experiment(("peg", "kits"), seed=13, mode="paired", feedback="compare-fields")


@pytest.mark.sim
def test_same_replay_two_isolated_observers_one_arm_gets_fields_no_paid_calls(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def reply(body):
        requests.append(body["messages"][-1]["content"])
        return generated(f"""test_label={len(requests)}
def act(obs):
    if mem: raise ValueError('end test')
    mem['n']=1
    robot.landmarks(obs,'piece')
    trace(1,0.125)
    trace(2,0.375)
    return [0.]*7
""")

    monkeypatch.setattr(model, "propose", reply)
    config = lab.Experiment(
        ("kits",),
        seed=9214,
        rounds=3,
        common=2,
        mode="local",
        feedback="compare-fields",
        train=1,
        validation=1,
        test=1,
    )
    root = lab.directory("fields")
    result = lab.execute(root, config, workers=1, limit=config.calls)
    assert len(requests) == config.calls == 4
    diag = result["diagnostics"]
    assert diag["replays"] == diag["matched"] == diag["fields_matched"] == 4
    assert result["paired"]["kits"]["intervention"] == "fields"
    assert all("Extra signal audit" in msg for msg in requests[2:])
    assert '"landmarks_by_name":{"piece":' in requests[2]
    assert '"pose_steps":1' in requests[2] and '"target_steps":' in requests[2]
    assert "landmarks_by_name" not in requests[3]
    assert len(list((root / "returns").glob("*.json"))) == 4
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unexpected provider"))
    assert (
        lab.execute(root, config)
        == lab.execute(root, config, workers=1, limit=config.calls)
        == result
    )
    path = root / "returns/kits-prefix-01.0.json"
    changed = logs.read(path)
    changed["fields"]["events"][0][1] = 8
    logs.write(path, changed)
    with pytest.raises(ValueError, match="two measurement streams"):
        lab.execute(root, config)
