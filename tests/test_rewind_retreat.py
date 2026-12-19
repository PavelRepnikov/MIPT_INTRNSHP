"""The isolated movement change must preserve the observer, prefix and comparison."""

import csv
from contextlib import closing
from dataclasses import asdict

import pytest

from evaluator import rollout, sandbox
from evaluator import simulator as sim
from rewind import check, deploy, design, engine, forward, motion, retreat, run
from search import logs


def test_only_first_target_changes_even_in_the_compiled_source():
    before = motion.menu()[22]
    after = retreat.zero_shift(22)
    assert asdict(before) == {**asdict(after), "shift": -34.25728}
    assert after.shift == 0 and after.ticks == 6 and not after.refit
    for parent in design.population():
        src = deploy.compile_candidate(parent, before)
        assert src.replace(b"'shift': -34.25728", b"'shift': 0.0") == deploy.compile_candidate(
            parent, after
        )
    with pytest.raises(ValueError):
        retreat.zero_shift(5)


def test_axis_sign_origin_timing_and_early_end():
    record = {"tip": [[x / 1000, 0, 0] for x in range(10, -1, -1)]}
    dx, n = retreat.advance(record, 2)
    assert dx == pytest.approx(-6) and n == 6
    assert check.travel(record, 2) == dx
    dx, n = retreat.advance(record, 9)
    assert dx == pytest.approx(-2) and n == 2
    assert check.travel(record, 9) == dx
    with pytest.raises(ValueError, match="warning"):
        retreat.advance(record, 12)


def test_standalone_review_tracks_digest_mismatches_even_when_outcomes_match(tmp_path, monkeypatch):
    row = {"parent": 8, "scene": 10, "episode": "good", "steps": 90, "outcome": "success"}
    logs.write(
        tmp_path / "forward.json",
        {
            "binding": {"assessment": "sealed"},
            "rows": [row],
            "summary": {"executions": 1, "mismatches": [], "commands": 90},
        },
    )
    monkeypatch.setattr(check, "HERE", tmp_path)
    key = 8, 10, 22
    check.replicas("forward", [key], {key: ("good", 90, "success", 2)}, "sealed")
    with pytest.raises(ValueError, match="differences"):
        check.replicas("forward", [key], {key: ("changed", 90, "success", 2)}, "sealed")


def record(outcome, positions):
    return {
        "end": 1,
        "radius": 0.025,
        "tip": [[x, 0, 0] for x in positions],
        "capture": {"rounded_channels": 0},
        "episode": {
            "task": "peg",
            "limit": 100,
            "seed": 456,
            "layout_hash": "layout",
            "reset_sensor_hash": "sensor",
            "actions": [[1.0]] * len(positions),
            "state_hashes": list(range(len(positions) + 1)),
            "outcome": outcome,
        },
    }


def test_prefix_and_native_success_checked_even_after_policy_failure(tmp_path):
    base = record("terminated", [-0.08, -0.07])
    ref = record("success", [-0.08, -0.01])
    for stage, m, result in (("screen", -2, base), ("search", 22, ref)):
        path = run.raw(tmp_path, stage, 1, 456, m)
        path.parent.mkdir(parents=True)
        logs.write(path, {"result": result})
    trial = {"start": ["screen", 1, 456], "result": record("policy_error", [-0.08])}
    case = {"group": "development", "parent": 1, "scene": 456, "trigger": 1, "selected": 1}
    row = retreat.measurements(tmp_path, 22, [case], [trial])[0]
    assert row["selected"] and not row["zero_shift"] and row["zero_shift_ticks"] == 0
    trial["result"] = record("policy_error", [-0.08, -0.01])
    with pytest.raises(ValueError, match="native"):
        retreat.evaluate(tmp_path, 22, case, trial)
    trial["result"] = record("success", [-0.06, -0.01])
    with pytest.raises(ValueError, match="prefix"):
        retreat.evaluate(tmp_path, 22, case, trial)
    with pytest.raises(ValueError, match="missing"):
        retreat.measurements(tmp_path, 22, [case], [])


def test_untriggered_rows_are_retained_without_extra_simulation(tmp_path):
    case = {
        "group": "seen",
        "parent": 1,
        "scene": 456,
        "trigger": None,
        "selected": 1,
        "original": 1,
    }
    assert retreat.measurements(tmp_path, 22, [case], [])[0]["zero_shift"] == 1
    with pytest.raises(ValueError, match="extra"):
        retreat.measurements(tmp_path, 22, [case], [False])
    with pytest.raises(ValueError, match="unchanged"):
        retreat.measurements(tmp_path, 22, [{**case, "original": 0}], [])


def test_difference_is_full_minus_neutral_on_every_assigned_start():
    rows = []
    for group in ("development", "seen", "new"):
        for i, (chosen, zero) in enumerate([(0, 1), (1, 0), (1, 0), (1, 1)]):
            row = {
                "group": group,
                "scene": 10 + i,
                "parent": 2,
                "trigger": None if i == 3 else 40,
                "selected": chosen,
                "zero_shift": zero,
            }
            if row["trigger"]:
                row.update(
                    steps=90,
                    rounded_channels=0,
                    selected_ticks=6,
                    zero_shift_ticks=6,
                    outcome="success" if zero else "terminated",
                    selected_axial_mm=-20,
                    zero_shift_axial_mm=0.1,
                )
            rows.append(row)
    result = retreat.summary(rows)
    assert result["executions"] == 9 and result["commands"] == 810
    assert "layout_interval_pp" not in result["development"]
    for key in ("new", "seen"):
        panel = result[key]
        assert panel["delta_pp"] == 25 and panel["wins"] == 3 and panel["zero_wins"] == 2
        assert panel["gains"] == 2 and panel["losses"] == 1
        assert panel["selected_median_axial_mm"] == -20
    saved = list(csv.DictReader(retreat.table(rows).decode().splitlines()))
    assert len(saved) == 12 and saved[-1]["steps"] == ""


@pytest.mark.sim
def test_zero_target_in_single_session_matches_replayed_boundary_on_old_layout(tmp_path):
    p = design.population()[0]
    seed = 460240031
    with closing(sim.make_env(sim.PEG, False)) as env:
        wrapper = engine.Instrument(env, tmp_path)
        base = engine.baseline(wrapper, design.source(p), seed)
        wrapper.replay = True
        t = base["end"]
        assert t == 69
        move = retreat.zero_shift(22)
        source = deploy.compile_candidate(p, move)
        live = sandbox.run_candidate(wrapper, source, seed=seed)
        engine.match(base, wrapper.packet(live), t)
        policy = engine.Prefix(base["episode"]["actions"][:t], move)
        replay = rollout.run_episode(wrapper, policy, seed=seed)
        assert forward.identity(asdict(live)) == forward.identity(asdict(replay))
