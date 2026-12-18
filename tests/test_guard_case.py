import pytest

from evaluator import sandbox
from guard import branch, common, scoring
from guard.case import design, run
from search import logs, program


def trial(outcome, identity, *, prefix=None, steps=23):
    return {
        "outcome": outcome,
        "motion": identity,
        "prefix": prefix or identity,
        "steps": steps,
        "exception": "KeyError" if outcome == "policy_error" else "",
        "line": 151 if outcome == "policy_error" else "",
    }


def data():
    good = trial("success", "a")
    bad = trial("policy_error", "b")
    miss = trial("truncated", "c", prefix="b", steps=100)
    added = trial("success", "d", prefix="b", steps=67)
    return {
        "parent": [good, bad, miss, bad],
        "open": [miss, added, added, miss],
        "guard": [good, added, miss, miss],
    }, ["both", "square", "default", "neither"]


def test_strict_success_requires_a_real_conversion_and_all_routed_motions():
    panels, flags = data()
    r = scoring.fixed(panels, flags)
    assert r["skill_preserving_recovery"] is True and r["complete_repair"] is True
    assert r["routing"]["prevented_loss"] == r["routing"]["blocked_gain"] == 1
    assert r["programs"]["guard"]["continued"] == 2
    assert r["programs"]["guard"]["exact_wins"] == r["programs"]["guard"]["fault_to_win"] == 1
    assert scoring.fixed_examples(panels) == {
        "recovery": 2,
        "protected": 1,
        "blocked": 3,
        "miss": 4,
    }
    panels["guard"][0] = trial("success", "moved")
    result = scoring.fixed(panels, flags)
    assert result["skill_preserving_recovery"] is False and result["complete_repair"] is True
    assert not result["programs"]["guard"]["exact_wins"]


@pytest.mark.parametrize(
    "kind", ["no_recovery", "gap", "no_key", "no_wins", "lost", "wrong_route", "fault"]
)
def test_failed_or_unassessable(kind):
    panels, flags = data()
    if kind == "no_recovery":
        panels["open"][1] = panels["guard"][1] = trial("truncated", "qq")
    if kind == "gap":
        panels["open"][1] = trial("interrupted", "")
    if kind == "no_key":
        panels["parent"][1]["exception"] = "TypeError"
    if kind == "no_wins":
        panels["parent"][0] = trial("truncated", "n")
    if kind == "lost":
        panels["guard"][0] = trial("truncated", "m")
    if kind == "wrong_route":
        panels["guard"][3] = trial("success", "else")
    if kind == "fault":
        panels["guard"][3] = trial("invalid_action", "n")
    r = scoring.fixed(panels, flags)
    assert r["skill_preserving_recovery"] is (
        None if kind in {"gap", "no_key", "no_wins"} else False
    )


def test_intervals_and_strata():
    assert scoring.wilson(0, 0) is None
    assert scoring.wilson(1, 1) == pytest.approx([20.654931, 100])
    assert scoring.wilson(0, 10) == pytest.approx([0, 27.75328])
    assert {scoring.stratum(a, b) for a in range(2) for b in range(2)} == set(scoring.STRATA)


def test_programs_use_the_registered_sources_exactly():
    saved = logs.read(common.fixed.LOCK)["policies"]
    c = design.policies()
    assert len(set(c.values())) == 3
    for tag, prior in (("parent", "parent"), ("open", "subset")):
        assert sandbox.identifier(c[tag]) == saved[prior]
    assert c["guard"].endswith(program.definitions(c["parent"]) + branch.DRIVER)


def test_unseen_panel_and_unique_physical_layouts():
    choices = design.schedule()
    assert choices == design.schedule()
    assert sorted(choices["order"]) == sorted(design.ROLES)
    assert len(set(choices["scenes"])) == len(choices["scenes"]) == 8192
    assert common.previous_seeds().isdisjoint(choices["scenes"])

    class Dummy:
        def __init__(self):
            self.layouts = {1: "a", 2: "a"}
            self.jobs = []

        journal = type("J", (), {"readonly": True})

        def execute(self, *args):
            pass

    with pytest.raises(ValueError, match="unique fixed layouts"):
        run.evaluate(Dummy(), {"scenes": [1, 2], "order": ["parent"]}, {"parent": b""})
