"""Exercise the schedule, public rule, stopping gates and reservation recovery."""

from collections import Counter
from itertools import batched, combinations, product

import pytest

from benchmarks import deepseek
from evaluator import simulator as sim
from quartet import decisions, metrics, protocol, runner
from search import logs, model
from study import design, register, rehearsal, workflow
from wrist import allocate
from wrist import protocol as pilot


def test_independent_panels_balanced_resource_accounting():
    plan = protocol.schedule()
    assert plan == protocol.schedule()
    assert plan["quartets"] == 12
    jobs = list(design.jobs(plan))
    assert len({j.key for j in jobs}) == 96
    assert {j.condition for j in jobs} == {"wrist", "fresh"}
    panels = plan["panels"][sim.PEG]
    assert [len(panels[k]) for k in workflow.STAGES] == [8, 20, 86]
    pool = [s for p in panels.values() for s in p] + [g["seed"] for g in plan["groups"]]
    assert len(pool) == len(set(pool)) == 162
    assert not set(pool) & protocol.excluded()
    orders = []
    for i, four in enumerate(batched(plan["groups"], 4), 1):
        assert {g["block"] for g in four} == {i}
        assert all(set(g["order"]) == set(protocol.ARMS) for g in four)
        orders.append(tuple(k for k, g in enumerate(four) if g["order"][0] == "wrist"))
    for six in batched(orders, 6):
        assert set(six) == set(combinations(range(4), 2))
    budget = plan["budget"]
    assert budget["live_call_cap"] == 816
    assert budget["proposal_slots"] == 960
    assert budget["completion_token_cap"] == 816 * 4096
    assert [budget[k] for k in workflow.STAGES] == [7680, 3840, 8256]
    assert budget["episodes"] == 19776
    assert register._prompts(plan) == register._prompts(pilot.schedule())


def test_each_founder_needs_two_observed_placement_arrivals_on_its_own():
    a = [
        {"request": k, "generation": k, "policy": k, "arrivals": v}
        for k, v in enumerate([1, 1, None])
    ]
    b = [dict(x) for x in a]
    b[1]["arrivals"] = 2
    result = allocate.pair(3, "wrist", a, b)
    assert result["choice"] == "fresh" and result["other_view"] == "wrist" and result["mismatch"]
    b[0]["generation"] = -1
    with pytest.raises(ValueError, match="Different initial"):
        allocate.pair(3, "wrist", a, b)


def test_weights_all_assignments_repeated_ties_and_empty_selection():
    for bits in product(range(2), repeat=4):
        entry = decisions.weights([-1] * 8, list(bits), [1 - x for x in bits])
        for method in entry.values():
            assert sum(method["deployed"]) == 144
            assert method["entered"] == [4 * p for p in method["deployed"]]
        m = sum(bits)
        assert entry["matched"]["deployed"] == [9 * (4 - m), 9 * m] * 4
        if m in (0, 4):
            assert entry["matched"] == entry["rule"]
    scores = [-1, 2, -1, -1, 0, 2, 0, 2]
    result = decisions.weights(scores, [0] * 4, [1] * 4)
    assert result["rule"]["deployed"] == [0, 0, 0, 0, 72, 0, 72, 0]
    assert result["other_rule"]["deployed"] == [0, 48, 0, 0, 0, 48, 0, 48]
    with pytest.raises(ValueError):
        decisions.weights([-2] * 8, [0] * 4, [1] * 4)


def test_keep_paid_study_and_rehearsal_separate(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No live credential, generation or simulation allowed")

    for module, key in ((deepseek, "token"), (model, "propose"), (sim, "make_env")):
        monkeypatch.setattr(module, key, forbidden)
    for path in (protocol.ROOT, register.ROOT, pilot.ROOT / "demo"):
        with pytest.raises(ValueError, match="separate"):
            runner.run("search", demo_root=path)
    for stage in workflow.STAGES:
        with pytest.raises(ValueError, match="--live"):
            runner.run(stage, demo_root=tmp_path, live=True)
    with pytest.raises(ValueError, match="--live"):
        runner.run("search")
    monkeypatch.setattr(register, "machine", dict)
    monkeypatch.setattr(rehearsal, "fixture", lambda *a: rejection())
    root = tmp_path / "rehearsal"
    assert runner.run("search", demo_root=root, stop=2) is None
    for stage in workflow.STAGES:
        runner.run(stage, demo_root=root)
    result = runner.run("test", demo_root=root, audit=True)
    assert len(result["selection"]["receipt"]["programs"]) == 8
    for choice in result["allocation"]["choices"]:
        assert choice["edit_arrivals"] == [None] * 3 and choice["choice"] == "fresh"
    proposals = [r for s in result["search"].values() for r in s["proposals"]]
    assert Counter(r["origin"] for r in proposals) == {"fixture": 28, "shared": 12}
    stats = metrics.analyze(result["selection"], result["test"], [20, 21])
    assert stats["methods"]["rule"]["deployed"]["zero_percent"] == 100
    assert stats["contrasts"]["primary"]["student_95_pp"] is None
    assert not (root / "allocation.json").exists()


def rejection():
    return {
        "source": "",
        "model": model.MODEL,
        "seconds": 0.0,
        "finish_reason": "length",
        "input_tokens": 10,
        "output_tokens": 4096,
    }


def test_resume_preserves_single_charge_and_requires_both_locks(tmp_path, monkeypatch):
    root = tmp_path / "synthetic"
    for name in ("ALLOCATION", "SELECTION"):
        monkeypatch.setattr(protocol, name, tmp_path / f"{name}.json")
    monkeypatch.setattr(protocol, "ROOT", root)
    identity = {
        "id": protocol.ID,
        "plan": protocol.schedule(demo=True),
        "registration": "stub",
        "commit": "stub",
        "simulators": {},
    }
    monkeypatch.setattr(protocol, "identity", lambda **kw: identity)
    monkeypatch.setattr(register, "machine", dict)
    monkeypatch.setattr(register, "git", lambda *args: b"")
    monkeypatch.setattr(deepseek, "token", lambda: "stub")
    calls = []

    def lost_once(body):
        calls.append(logs.digest(body))
        if len(calls) == 1:
            raise TimeoutError("sensitive details")
        return rejection()

    monkeypatch.setattr(model, "propose", lost_once)
    with pytest.raises(RuntimeError, match="Provider failure") as error:
        runner.run("search", live=True)
    assert "sensitive" not in str(error.value)
    with pytest.raises(ValueError):
        runner.run("validation")
    result = runner.run("search", live=True)
    slots = [p for s in result["search"].values() for p in s["proposals"]]
    assert len(calls) == 28
    assert sum(p["status"] == "interrupted" for p in slots) == 2
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("Unexpected reading of credentials"))
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("Unexpected request"))
    for current, following, path in (
        ("search", "validation", protocol.ALLOCATION),
        ("validation", "test", protocol.SELECTION),
    ):
        with pytest.raises(ValueError, match="Freeze and commit"):
            runner.run(following)
        assert not (root / following).exists()
        assert runner.freeze_decision(current) == path
        with pytest.raises(ValueError):
            runner.freeze_decision(current)
        monkeypatch.setattr(register, "publication", lambda _: "registered")
        runner.run(following)
    result = runner.run("test", audit=True)
    assert logs.read(protocol.SELECTION) == result["selection"]
    assert len(calls) == 28
    with pytest.raises(ValueError, match="frozen"):
        runner.run("search", live=True)
    logs.write(protocol.ALLOCATION, {**result["allocation"], "choices": []})
    with pytest.raises(ValueError, match="Freeze and commit"):
        runner.run("test", audit=True)
    with pytest.raises(FileExistsError):
        protocol.freeze()
