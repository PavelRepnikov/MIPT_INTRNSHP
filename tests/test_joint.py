"""Checks for bounded edits, isolation, matched budgets and complete replay."""

import copy
import hashlib
import json
from dataclasses import asdict, replace

import numpy as np
import pytest

from evaluator import protocol, sandbox
from joint import design, evolution, experiment, ideas, measure, policy, runner, stats
from joint.__main__ import demo
from joint.policy import BLOCKS, BOUNDS, INCUMBENT, START, Recipe
from search import logs, model


def reply(recipe=INCUMBENT):
    return {
        "model": model.MODEL,
        "input_tokens": 800,
        "output_tokens": 180,
        "seconds": 0.5,
        "finish_reason": "stop",
        "source": json.dumps({"idea": "Try a long grip.", "policy": asdict(recipe)}),
    }


def test_json_only_and_bounded():
    assert ideas.decode(reply()) == (INCUMBENT, "parsed")
    assert ideas.decode(None) == (None, "missing")
    assert ideas.decode({**reply(), "finish_reason": "length"}) == (None, "incomplete")
    raw = reply()["source"]
    for bad in (
        raw.replace("55", "55.0"),
        raw.replace("55", "true"),
        raw.replace("55", "79"),
        raw.replace("55", '55, "rear_pct": 55'),
        raw.replace("side10", "side"),
        raw.replace("55", '"__import__(1)"'),
        "[]",
        "x = 0",
        raw * 80,
    ):
        assert ideas.decode({**reply(), "source": bad}) == (None, "invalid")
    for name, (low, high, _) in BOUNDS.items():
        for value in (low - 1, high + 1, False):
            with pytest.raises(ValueError):
                replace(START, **{name: value})


def test_no_source_or_diagnostics_in_feedback():
    prompt = ideas.request(
        0,
        [
            {
                "recipe": asdict(START),
                "wins": 2,
                "starts": 32,
                "win_steps": 150,
                "policy": "SECRET",
                "scene": "SECRET",
                "distance": "SECRET",
            }
        ],
    )
    assert "SECRET" not in repr(prompt)
    assert '"wins":2' in prompt["messages"][-1]["content"]


def test_source_and_ablations():
    references = policy.references()
    assert len(set(references.values())) == 5
    assert policy.controller(INCUMBENT, fallback=False) == references["incumbent"]
    assert policy.controller(INCUMBENT) == policy.incumbent() + policy.recovery()
    assert policy.controller(replace(START, lead=3)) == references["start"]
    assert policy.variants(INCUMBENT)["start_grasp_no_refit"] == references["start"]
    for i in [0, 1]:
        choice = Recipe(**{key: limits[i] for key, limits in BOUNDS.items()})
        assert len(policy.controller(choice)) <= protocol.MAX_SOURCE
        assert policy.controller(choice).endswith(policy.recovery())
    different = replace(START, side10=1, up10=-2, looks=2, lead=8)
    text = policy.core(different)
    assert b"target[:3, 1:3]" in text
    assert b"in (12, 18)" in text
    assert policy.variants(different)["no_refit"] == policy.controller(replace(different, looks=0))


def test_mutations_respect_the_requested_blocks_at_extremes():
    for i in range(60):
        start = Recipe(**{key: limits[i % 2] for key, limits in BOUNDS.items()}).effective()
        for blocks in [(key,) for key in BLOCKS] + [tuple(BLOCKS)]:
            v = evolution.mutate(start, i, {start}, blocks=blocks, fine=i % 3 == 0)
            assert v.changed(start) == list(blocks)
            assert v == v.effective()


def test_selection_uses_all_wins_before_speed_and_slot():
    base = {"policy": "a", "starts": 32, "wins": 5, "errors": 0, "win_steps": 470, "slot": 4}
    better = {**base, "wins": 6, "errors": 2, "win_steps": 590}
    slower = {**base, "policy": "b", "win_steps": 475}
    earlier = {**base, "policy": "c", "slot": 0}
    assert evolution.elite([base, earlier, better, slower], 3) == [better, earlier, slower]


def test_budget_and_no_scene_overlap():
    plan = design.schedule()
    used = design.blocked()[0]
    panels = [s for stage in design.STAGES for s in design.panels(plan, stage)]
    assert len(panels) == len(set(panels)) == 1088 and set(panels).isdisjoint(used)
    assert sum(design.CALLS.values()) == 34
    assert [plan[k] for k in ("slots", "finalists", "tune_slots", "confirm_slots", "overlap")] == [
        19,
        3,
        51,
        10,
        128,
    ]


class Fixture:
    def __init__(self):
        self.sent = []
        self.charges = {}

    def ask(self, tag, body):
        self.sent.append(tag)
        if len(self.sent) == 1:
            return None
        return reply(evolution.blind(tag))

    def batch(self, panel, scenes, programs):
        self.charges[panel] = self.charges.get(panel, 0) + len(scenes) * len(programs)
        return {
            k: [{"win": int((s + len(raw)) % 3 > 0), "steps": 99, "error": 0} for s in scenes]
            for k, raw in programs.items()
        }


def test_pipeline_shared_replies_and_independent_tests():
    plan = design.schedule()
    plan["groups"] = plan["groups"][:1]
    fixture = Fixture()
    results = {}
    for stage in design.STAGES:
        results[stage] = experiment.run(stage, plan, results, fixture)
    methods = results["search"]["groups"][0]["methods"]
    assert results["propose"]["founders"][0][0]["status"] == "missing"
    assert len(set(fixture.sent)) == 7
    assert fixture.charges == {
        "screen": 912,
        "validate": 288,
        "tune": 42 * 32,
        "confirm": 640,
        "test": 11 * 512 + 3 * 128,
    }
    for i in range(3):
        assert (
            methods["joint"]["screen"][1 + 3 * i]["policy"]
            == methods["staged"]["screen"][3 + 3 * i]["policy"]
        )
    for name, rows in methods.items():
        assert len(rows["validate"]) == 3
        assert rows["choice"] == min(rows["validate"], key=evolution.rank)
        for r in rows["screen"]:
            if name == "staged":
                assert len(r["changed"]) <= 1
            if name != "staged" and r["origin"] in ("nearby", "mutate"):
                assert set(r["changed"]) == set(BLOCKS)
    chosen = results["refine"]["choice"]
    assert chosen["policy"] != plan["references"]["incumbent_rescue"]
    assert results["assessment"]["policies"]["selected"]["policy"] == chosen["policy"]


def test_reservations_cannot_be_charged_twice(tmp_path, monkeypatch):
    file = tmp_path / "call.json"
    item = {"body": ideas.request(0)}
    sent = []

    def provider(body):
        sent.append(body)
        return reply()

    monkeypatch.setattr(model, "propose", provider)
    with pytest.raises(ValueError):
        runner.request_once(file, item, False)
    received = runner.request_once(file, item, True)
    assert (
        received == runner.request_once(file, item, True) == runner.request_once(file, item, False)
    )
    with pytest.raises(ValueError):
        runner.request_once(file, {"body": ideas.request(2)}, True)
    logs.write(file, {"identity": item})
    assert runner.request_once(file, item, True)["status"] == "interrupted"
    assert len(sent) == 1


def test_failed_call_remains_spent_and_error_text_stays_private(tmp_path, monkeypatch):
    def fail(_):
        raise RuntimeError("PRIVATE")

    monkeypatch.setattr(model, "propose", fail)
    file = tmp_path / "call.json"
    item = {"body": ideas.request(1)}
    with pytest.raises(RuntimeError, match="spent"):
        runner.request_once(file, item, True)
    assert "PRIVATE" not in file.read_text()
    assert runner.request_once(file, item, True)["status"] == "failed"


def test_reject_incomplete_or_inconsistent_execution():
    bind = measure.binding("prior", "search", "screen", 123, sandbox.identifier(b"x"))
    reset = (logs.digest([{}, "layout", "state"]), "frame")
    episode = {
        "task": design.sim.PEG,
        "seed": 123,
        "limit": 100,
        "actions": [[0] * 7],
        "state_hashes": ["state", "other"],
        "layout_hash": "layout",
        "reset_sensor_hash": "frame",
        "outcome": "success",
    }
    packet = {
        "binding": bind,
        "interruptions": 0,
        "result": {
            "episode": episode,
            "policy": bind["policy"],
            "capture": {"rounded_channels": 0, "raw_sensor_sha256": "frame"},
            "simulator": {},
            "tip": [[0, 0, 0]],
            "radius": 0.018,
        },
    }
    assert measure.check(packet, bind, reset) == {"win": 1, "steps": 1, "error": 0}
    with pytest.raises(ValueError):
        measure.check({"binding": bind}, bind, reset)
    with pytest.raises(ValueError):
        measure.check(packet, bind, ("bad", "frame"))
    copy1 = copy.deepcopy(packet)
    copy1["result"]["tip"][0][0] = -0.05
    with pytest.raises(ValueError):
        measure.check(copy1, bind, reset)
    copy1["result"]["episode"]["outcome"] = "policy_timeout"
    assert measure.check(copy1, bind, reset) == {"win": 0, "steps": 1, "error": 1}


def test_reset_binding(tmp_path):
    folder = tmp_path / "starts"
    folder.mkdir()
    record = folder / "123.bin"
    raw = b"x" * 64 + b"frame"
    record.write_bytes(hashlib.sha256(raw).digest() + raw)
    assert measure.reset(tmp_path, 123) == ("x" * 64, hashlib.sha256(b"frame").hexdigest())
    record.write_bytes(record.read_bytes() + b".")
    with pytest.raises(ValueError):
        measure.reset(tmp_path, 123)


def test_paired_contrasts_include_losses_and_shared_columns():
    indicator = stats.successes({"outcomes": "W-E", "starts": 3, "wins": 1, "errors": 1})
    assert indicator.tolist() == [1, 0, 0]
    out = stats.contrasts(np.array([[1, -1], [1, -1]]), draws=500)
    assert out == {
        "n": 4,
        "gains": 2,
        "losses": 2,
        "delta": 0,
        "interval": [-1.0, 1.0],
        "by_group": [0, 0],
    }
    assert stats.contrasts(np.array([[1, 1], [-1, -1]]), draws=500)["interval"] == [-1.0, 1.0]


@pytest.mark.sim
def test_bound_controller_and_fresh_worker_replay(tmp_path):
    demo(tmp_path, 2)
