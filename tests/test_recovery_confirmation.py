from types import SimpleNamespace

import pytest

from evaluator import sandbox
from recovery import protocol as p
from recovery.confirmation import check, run
from recovery.confirmation import design as d
from recovery.subsets import design as phases
from recovery.transfer import design as transfer
from search import program


def observation(outcome, motion="a", steps=20, prefix=None):
    return {
        "outcome": outcome,
        "motion": motion,
        "prefix": prefix or motion,
        "steps": str(steps),
        "exception": "KeyError" if outcome == "policy_error" else "",
        "line": "151" if outcome == "policy_error" else "",
    }


def test_complete_repair_requires_the_error_a_preserved_win_and_complete_observation():
    win = observation("success")
    error = observation("policy_error")
    clean = observation("truncated", "long", 100, "a")
    before = [win, error, clean]
    result = check.compare(before, [win, clean, clean])
    assert result["complete_repair"] is True
    assert result["fault_to_win"] == 0 and result["fault_to_miss"] == 1
    assert result["kept_identical"] == result["continued"] == 1
    changed = check.compare(before, [clean, win, win])
    assert changed["wins"] == 2 and changed["complete_repair"] is False
    assert changed["lost"] == 1 and changed["gained"] == 2 and changed["fault_to_win"] == 1
    assert check.compare(before, [win, win, error])["complete_repair"] is False
    assert check.compare(before, [win, win, observation("interrupted")])["complete_repair"] is None
    assert check.compare([error], [win])["complete_repair"] is None
    assert check.compare([win], [win])["complete_repair"] is None
    assert check.compare([win, {**error, "line": "150"}], [win, clean])["complete_repair"] is None


def test_a_win_with_changed_motion_is_still_retained_but_zero_commands_are_no_continuation():
    before = [observation("success"), observation("policy_error", "empty", 0)]
    after = [observation("success", "new"), observation("success", "new", 20, "empty")]
    result = check.compare(before, after)
    assert result["complete_repair"] is True and result["kept"] == 1
    assert result["kept_identical"] == result["continued"] == 0
    assert result["fault_to_win"] == 1 and result["gained"] == 1


def test_conditional_score_intervals_handle_extreme_counts():
    assert check.wilson(0, 0) is None
    assert check.wilson(1, 1) == pytest.approx([20.654931, 100])
    assert check.wilson(0, 10) == pytest.approx([0, 27.75328])
    assert check.wilson(5, 10) == pytest.approx([23.65931, 76.34069])
    with pytest.raises(ValueError):
        check.wilson(2, 1)


def test_disjoint_reproducible_panel():
    plan = d.schedule()
    assert d.schedule() == plan and len(set(plan["scenes"])) == 2048
    original = p.schedule()
    assert set(plan["scenes"]).isdisjoint(
        p.excluded().union(original["survey"], original["test"], phases.scenes(), transfer.scenes())
    )
    assert plan["order"] == ["subset", "full", "other", "parent"]


def test_sources_reproduce_each_observed_mask_and_match_the_existing_registry():
    data = d.policies()
    assert set(data) == set(d.ROLES) and len({sandbox.identifier(v) for v in data.values()}) == 4
    first = program.definitions(data["parent"]).decode().splitlines()
    assert first[150].strip() == "target = mem['target0']"
    programs = {
        role: program.validate(program.definitions(raw).decode()) for role, raw in data.items()
    }
    for name in ("grasp", "transport", "place"):
        assert programs["subset"].phases[name]["hash"] == programs["parent"].phases[name]["hash"]


def test_study_rejects_repeated_physical_layouts(monkeypatch):
    monkeypatch.setattr(d, "N", 2)

    class Runner:
        journal = SimpleNamespace(readonly=True)

        def __init__(self):
            self.jobs = []
            self.layouts = {1: "a", 2: "b"}

        def execute(self, slot, role, data, scenes):
            assert slot == 170 and data == role and scenes == [1, 2]
            self.jobs.append(role)

    trial = Runner()
    plan = {"scenes": [1, 2], "order": list(d.ROLES)}
    result = run.evaluate(trial, plan, {k: k for k in d.ROLES})
    assert result["jobs"] == list(d.ROLES) and result["positions"] == 8
    bad = Runner()
    bad.layouts[1] = "b"
    with pytest.raises(ValueError, match="unique case"):
        run.evaluate(bad, plan, {k: k for k in d.ROLES})
