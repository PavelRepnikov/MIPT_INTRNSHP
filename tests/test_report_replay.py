"""Cross-check technical replay and its refusal to overlook changed trajectories."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from report import replay
from search import evaluation, logs


def test_catalogue_checks_every_assigned_run_offline(monkeypatch):
    def forbidden(*args):
        pytest.fail("The replay plan must not create an environment")

    monkeypatch.setattr(sim, "make_env", forbidden)
    programs, cases, paths = replay.catalogue()
    reference = logs.read(replay.REFERENCE)
    plan = replay._plan(cases, paths, reference)
    assert plan["assignments"] == 5304
    assert plan["episodes"] == 896
    assert plan["actions"] == 87047
    assert plan["programs"] == len(programs) == 71
    assert len({file for group in paths.values() for file in group}) == plan["assignments"]
    assert set(programs) == set(reference)
    assert all(
        c["search"] == (p.parts[1] == "searches") for k, c in cases.items() for p in paths[k]
    )
    reference.pop(next(iter(reference)))
    with pytest.raises(ValueError, match="Incomplete"):
        replay._plan(cases, paths, reference)


def episode(scene):
    return {
        "policy": "demo",
        "episode": {
            "task": sim.PEG,
            "seed": scene,
            "actions": [[0.0] * 7],
            "state_hashes": ["before", "after"],
            "layout_hash": "layout",
            "reset_sensor_hash": "sensor",
            "outcome": "success",
            "policy_s": 0.1,
            "elapsed_s": 0.2,
        },
        "success": True,
        "simulator": {},
        "monitor": {},
        "diagnosis": {"first": None},
        "cost": {"ik_calls": 0, "geometry_s": 0.0},
        "capture": {"rounded_channels": 0},
    }


def case(scene):
    trial = evaluation.summarize(episode(scene))
    return {
        "steps": 1,
        "outcome": "success",
        "search": True,
        "actions_hash": trial["actions"],
        "reset_hash": trial["reset"],
        "progress": 0,
        "first_failure": "",
        "stable": 0,
        "clearance": "",
        "ik_calls": 0,
    }


def test_replay_checks_timings_inputs_and_physics_separately():
    data = episode(5)
    previous = deepcopy(data)
    expected = case(5)
    digest = replay._check(data, ("demo", 5), expected)
    assert data == previous
    data["cost"]["geometry_s"] = 10
    data["episode"]["elapsed_s"] = 30
    data["capture"]["rounded_channels"] = 1
    assert replay.fingerprint(data) == digest
    data["episode"]["reset_sensor_hash"] = "changed"
    with pytest.raises(ValueError, match="reset_hash"):
        replay._check(data, ("demo", 5), expected)
    data = episode(5)
    data["episode"]["state_hashes"].pop()
    with pytest.raises(ValueError, match="state count"):
        replay._check(data, ("demo", 5), expected)
    data = episode(5)
    data["diagnosis"]["stable"] = True
    with pytest.raises(ValueError, match="stable"):
        replay._check(data, ("demo", 5), expected)


def test_resume_verifies_recorded_prefix_before_loading_simulator(tmp_path, monkeypatch):
    calls = []

    def step(env, program, scene, **features):
        assert program == b"controller"
        assert features == {"camera": True, "entry": True, "diagnose": True}
        calls.append(scene)
        return episode(scene)

    monkeypatch.setattr(evaluation, "evaluate", step)
    monkeypatch.setattr(sim, "make_env", lambda *a: SimpleNamespace(close=lambda: None))
    dest = tmp_path / "replay"
    cases = {("demo", i): case(i) for i in [3, 5]}
    reference = {"demo": {str(i): replay.fingerprint(episode(i)) for i in (3, 5)}}

    def run(**kwargs):
        return replay.run(dest, {"demo": b"controller"}, cases, reference, **kwargs)

    with pytest.raises(ValueError, match="stop boundary"):
        run(stop_after=0)
    assert not dest.exists()
    assert not run(stop_after=1)["complete"]
    assert calls == [3]
    with pytest.raises(FileExistsError):
        run()
    assert run(resume=True)["state_hashes"] == 4
    assert calls == [3, 5]

    def forbid(*args):
        pytest.fail("No further episodes expected")

    monkeypatch.setattr(sim, "make_env", forbid)
    timing = (dest / "timing.json").read_bytes()
    assert run(resume=True)["complete"]
    assert timing == (dest / "timing.json").read_bytes()
    first = dest / "00001.json"
    changed = logs.read(first)
    changed["episode"]["state_hashes"][-1] = "different"
    logs.write(first, changed)
    with pytest.raises(ValueError, match="Physical trajectory"):
        run(resume=True)
    first.rename(dest / "original.json")
    with pytest.raises(ValueError, match="Missing"):
        run(resume=True)
