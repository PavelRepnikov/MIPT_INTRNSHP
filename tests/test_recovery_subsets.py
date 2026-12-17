import random
from collections import Counter

import pytest

from evaluator import sandbox
from evaluator import simulator as sim
from recovery import protocol as p
from recovery.subsets import design as d
from recovery.subsets import run
from search import logs, program
from study.ledger import Journal


def fixture(change=0, reverse=False):
    fields = list(d.BITS.items())
    if reverse:
        fields.reverse()
    parts = []
    for name, bit in fields:
        prefix = "    def helper():\n        return 2\n" if bit & change else ""
        value = "helper()" if prefix else "1"
        parts.append(f"def {name}(obs, mem, tick, cycle):\n{prefix}    return {value}, True\n")
    return program.validate("\n# shared\n".join(parts))


def panel(faults=0, wins=0):
    return ["success"] * wins + ["invalid_action"] * faults + ["truncated"] * (8 - wins - faults)


def test_all_subset_orders_and_budget():
    plan = p.schedule()
    assert d.scenes() == d.scenes()
    assert len(set(d.scenes())) == d.N == 64
    assert set(d.scenes()).isdisjoint(p.excluded().union(plan["survey"], plan["test"]))
    assert 8 * sum(d.TOTAL.values()) == 11_440
    for full in range(16):
        proper = d.masks(full)
        assert len(proper) == max(0, 2 ** full.bit_count() - 2)
        assert proper == sorted(set(proper))
        assert not {0, full}.intersection(proper)
        assert all(not k & ~full for k in proper)


def test_splice_uses_only_exact_donors_in_parent_order():
    parent = fixture()
    child = fixture(15, reverse=True)
    for k in d.masks(15):
        mixed = d.splice(parent, child, k)
        assert mixed.source == fixture(k).source
        assert d.mask(parent, mixed) == k
        assert d.mask(mixed, child) == (15 ^ k)
    for invalid in [0, 15, 16, -1]:
        with pytest.raises(ValueError, match="proper subset"):
            d.splice(parent, child, invalid)


def test_skip_out_of_bounds_source_but_report_invalid_construction(monkeypatch):
    parent, child = fixture(), fixture(7)

    def reject(*args):
        raise ValueError("phase definitions exceed byte limit")

    monkeypatch.setattr(program, "validate", reject)
    assert run.assemble(parent, child, 4) == (None, "phase definitions exceed byte limit")
    with pytest.raises(ValueError, match="proper subset"):
        run.assemble(parent, child, 8)


def test_lookup_uses_actual_function_locations_including_nested_helper():
    parent = fixture(3, True)

    def trial(name):
        return {
            "feedback": {
                "outcome": "policy_error",
                "fault": {"line": parent.phases[name]["start"] + 2, "exception": "TypeError"},
            }
        }

    assert d.site(parent, [trial("grasp")] * 8) == 2
    with pytest.raises(ValueError, match="one original"):
        d.site(parent, [trial("grasp"), trial("perceive")])


def test_full_site_other_and_hybrid_deployments():
    values = {k: panel(5) for k in range(16)}
    values.update({0: panel(4), 4: panel(1), 11: panel(0), 15: panel(1), 9: panel()})
    result = d.decide(values, 15, 4)
    assert result["selected"] == {"full": 15, "site": 4, "other": 11, "subset": 9}
    assert result["smaller_as_good"] == [4, 9, 11]
    values[2] = values[1] = panel(0)
    assert d.decide(values, 15, 4)["selected"]["subset"] == 1
    values[8] = panel(3, 1)
    assert d.decide(values, 15, 4)["selected"]["subset"] == 8
    assert 8 not in d.decide(values, 15, 4)["smaller_as_good"]


@pytest.mark.parametrize("gap", [[], panel()[:7], ["interrupted"] * 8, ["unavailable"] * 8])
def test_parent_fallback_protects_individual_successes_and_missing(gap):
    changed_win = panel(0, 1)[::-1]
    result = d.decide({0: panel(4, 1), 1: gap, 4: changed_win, 5: panel(4, 2)}, 5, 4)
    assert not result["passing"]
    assert result["selected"] == dict.fromkeys(d.RULES, 0)


def test_absent_revision_and_unchanged_function():
    assert d.decide({0: panel(3)}, 0, 4)["selected"] == dict.fromkeys(d.RULES, 0)
    assert d.decide({0: panel(3), 2: panel(1)}, 2, 4)["selected"] == {
        "full": 2,
        "site": 0,
        "other": 2,
        "subset": 2,
    }
    with pytest.raises(ValueError, match="coverage"):
        d.decide({0: panel(3), 3: panel()}, 3, 1)


def test_duplicate_deployments_have_one_source_and_keep_all_13_entries():
    parent = {
        "parent": "original",
        "arms": {
            arm: {
                "policies": {"1": "mixed", "3": "revision"},
                "selected": {"full": 3, "site": 1, "other": 0, "subset": 1},
            }
            for arm in reversed(p.ARMS)
        },
    }
    entries, order = d.order(parent, random.Random(d.ORDER))
    assert list(entries) == ["parent", *(f"{a}_{r}" for a in p.ARMS for r in d.RULES)]
    assert Counter(entries.values()) == {"original": 4, "mixed": 6, "revision": 3}
    check = ["original", "revision", "mixed"]
    random.Random(d.ORDER).shuffle(check)
    assert order == check


class MockTrials:
    def __init__(self):
        self.calls = []

    def one(self, path, job, scene, data, *, search):
        self.calls.append(scene)
        if scene == 2:
            return None
        return {"episode": {"layout_hash": str(scene), "outcome": "truncated"}}


@pytest.mark.parametrize("stage", d.STAGES)
def test_accounting_survives_reconstruction_with_gap(tmp_path, stage):
    data = fixture().source
    diagnostic = stage == "screen"
    for audit in [False, True]:
        journal = Journal(tmp_path / stage, "fixed", readonly=audit)
        trials = MockTrials()
        run_one = run.Experiment(journal, trials, {})
        name = "masked01" if diagnostic else "policy00"
        result = run_one.execute(15, name, data, [1, 2, 3])
        assert trials.calls == ([1, 2] if diagnostic else [1, 2, 3])
        assert result == (
            ["truncated"] if diagnostic else ["truncated", "interrupted", "truncated"]
        )
        assert run_one.jobs[0]["policy"] == sandbox.identifier(data)
        journal.finish(run_one.jobs)
        path = tmp_path / stage / sim.PEG / "0015" / name
        assert (path / "program.py").read_bytes() == data
        assert (
            logs.read(path / ("decision.json" if diagnostic else "panel.json"))["outcomes"]
            == result
        )


def test_collision_and_invalid_assembly_never_supply_extra_positions(tmp_path):
    journal = Journal(tmp_path / "screen", "fixed")
    trials = MockTrials()
    expt = run.Experiment(journal, trials, {"panels": [list(range(8))], "assignments": [0]})
    assert not expt.diagnostic(1, "context", 3, None, "too large")
    assert expt.positions == 8
    assert trials.calls == []
    expt.excluded.add("0")
    with pytest.raises(ValueError, match="matched layout"):
        expt.diagnostic(1, "context", 5, fixture().source, "")


def test_end_to_end_screen_preserves_fallback_and_rejected_full_revision(monkeypatch):
    parent = fixture()
    partial = fixture(3)
    exception = {"exception": "TypeError", "line": parent.phases["grasp"]["start"] + 1}

    def rows(body, outcomes):
        trials = [{"feedback": {"outcome": x}} for x in outcomes]
        for trial in trials:
            if trial["feedback"]["outcome"] == "policy_error":
                trial["feedback"]["fault"] = exception
        return (
            {
                "policy": sandbox.identifier(body.source) if body else None,
                "trials": trials,
                "changed": ["perceive", "grasp"] if body is partial else [],
            },
            body,
        )

    data = {
        "parent": rows(parent, ["policy_error"] * 2 + panel()[:6]),
        "context": rows(partial, panel(2)),
        "masked": rows(None, []),
        "usual": rows(partial, panel(1)),
    }
    monkeypatch.setattr(run, "original", lambda _, arm: data[arm])
    pair = {
        "slot": 10,
        "policy": data["parent"][0]["policy"],
        "order": ["context", "masked", "usual"],
    }
    previous = {
        "parent": pair["policy"],
        "arms": {
            arm: {
                "policy": data[arm][0]["policy"],
                "gate": "adopt" if arm == "usual" else "no_reduction",
            }
            for arm in p.ARMS
        },
    }
    calls = []

    def submit(slot, arm, k, raw, reason):
        assert not reason and raw == fixture(k).source
        calls.append((slot, arm, k))
        return panel(0 if k == 1 else 2)

    result = run.screen_one(pair, previous, submit)
    assert calls == [(10, a, i) for a in ("context", "usual") for i in [1, 2]]
    assert result["site"] == 2
    assert result["arms"]["masked"]["full"] == 0
    assert result["arms"]["context"]["selected"] == {"full": 0, "site": 0, "other": 1, "subset": 1}
    assert result["arms"]["usual"]["selected"] == {"full": 3, "site": 0, "other": 1, "subset": 1}
    assignments, order = d.order(result, random.Random(d.ORDER))
    assert len(order) == 3 and len(assignments) == 13
    previous["arms"]["context"]["gate"] = "adopt"
    with pytest.raises(ValueError, match="unchanged full"):
        run.screen_one(pair, previous, submit)


def test_failed_screen_cannot_pass_even_when_partial_fault_count_was_smaller():
    values = {0: panel(8), 1: panel(0)[:7], 2: [], 3: panel(8)}
    assert d.decide(values, 3, 2) == {
        "selected": dict.fromkeys(d.RULES, 0),
        "passing": [],
        "smaller_as_good": [],
    }
