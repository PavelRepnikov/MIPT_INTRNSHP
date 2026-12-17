"""Independent repeats must be comparable, lossless and separate from the outcomes."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from evaluator import sandbox
from evaluator import simulator as sim
from recovery import observations, replay
from search import logs
from wrist import repeat


def test_incomplete_leaves_one_gap_then_unscheduled_positions():
    row = {
        "status": "incomplete",
        "policy": "candidate:x",
        "trials": [{"feedback": {"outcome": "success"}}],
    }
    assert observations.diagnostic(row) == ["success", "interrupted"] + ["unavailable"] * 6
    row["status"] = "accepted"
    with pytest.raises(ValueError, match="length"):
        observations.diagnostic(row)


def test_deduplicate_only_within_the_same_stage(tmp_path):
    source = b"raise RuntimeError('Test data')"
    policy = sandbox.identifier(source)

    def series(stage, slot, arm):
        folder = tmp_path / stage / arm
        folder.mkdir(parents=True)
        program = folder / "program.py"
        program.write_bytes(source)
        logs.write(
            folder / "41.json", {"episode": {"seed": 41, "outcome": "success"}, "policy": policy}
        )
        return observations.Series(
            folder, program, slot, arm, policy, (41, 42), ("success", "unavailable")
        )

    study = SimpleNamespace(
        order=lambda stage: [(1, "context"), (1, "usual")],
        series=series,
        data={s: {"executions": {"episodes": 2}} for s in ("test", "repairs")},
    )
    cases = replay.catalogue(study, "test")
    assert len(cases) == 1
    assert len(next(iter(cases.values())).paths) == 2
    assert cases.keys().isdisjoint(replay.catalogue(study, "repairs"))


def example(tmp_path):
    source = b"sample"
    policy = sandbox.identifier(source)
    item = {
        "episode": {
            "actions": [[0.0] * 7],
            "state_hashes": ["a", "b"],
            "milestones": {},
            "seed": 5,
            "outcome": "success",
            "elapsed_s": 0.1,
            "policy_s": 0.1,
            "reset_sensor_hash": "frame",
            "task": sim.PEG,
            "limit": 100,
            "layout_hash": "layout",
            "error_type": None,
        },
        "capture": {"rounded_channels": 0},
        "simulator": {},
        "policy_timeout_s": 5.0,
        "success": True,
        "policy": policy,
    }
    file = tmp_path / "5.json"
    logs.write(file, item)
    program = tmp_path / "program.py"
    program.write_bytes(source)
    return repeat.Case("test", sim.PEG, policy, 5, (file,), program, False, False), item


def test_no_retry_of_uncertain_repeat(tmp_path, monkeypatch):
    case, _ = example(tmp_path)

    def interrupt(*args, **kwargs):
        raise RuntimeError("interruption")

    monkeypatch.setattr(replay.evaluation, "evaluate", interrupt)
    output = tmp_path / "out.json"
    args = (case.key(), case, output)
    with pytest.raises(RuntimeError, match="interruption"):
        replay.execute(args)
    saved = logs.read(output)
    assert saved == {"pending": case.key()}
    with pytest.raises(ValueError, match="reservation"):
        replay.execute(args)
    (row,) = replay.compare("test", case.key(), case, saved, None, tmp_path)
    assert row["classification"] == "missing" and row["native_changed"] is None


def test_disagreement_is_preserved_in_full(tmp_path):
    case, item = example(tmp_path)
    fresh = deepcopy(item)
    fresh["episode"].update(outcome="truncated", state_hashes=["a", "c"])
    fresh["success"] = False
    packet = repeat.pack(item, fresh)
    assert "record" in packet
    checker = SimpleNamespace(_check=lambda *a: None)
    (row,) = replay.compare("test", case.key(), case, packet, checker, tmp_path)
    assert row["native_changed"] and row["state_hashes_changed"]
    assert row["classification"] != "exact" and row["after"] == "truncated"
    assert logs.read(case.paths[0]) == item
    packet["record"]["success"] = True
    with pytest.raises(ValueError, match="reconstructed"):
        list(replay.compare("test", case.key(), case, packet, checker, tmp_path))
