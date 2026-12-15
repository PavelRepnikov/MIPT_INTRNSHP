from types import SimpleNamespace

import pytest

from report import refit_cases


def test_examples_are_first_in_panel_with_no_unobserved_comparator():
    policies = {"parent": "p", "full": "s", "hide_peg": "h", "hide_opening": "o", "hide_both": "h"}
    scenes = [91, 7, 9, 10, 5, 4]
    # The first layout has a missing sibling. Two gains and one reversal follow.
    outcomes = ["s", "sh", "s", "ph", "s", "ph"]
    values = {
        (source, scene): {"native": source in wins, "lost": scene == 91 and source == "o"}
        for scene, wins in zip(scenes, outcomes, strict=True)
        for source in "psho"
    }
    examples, counts = refit_cases.choose(policies, scenes, values)
    assert examples == {7: ["first", "gained"], 9: ["depends"], 10: ["lost", "reversed"]}
    assert counts == {"first": 5, "gained": 3, "lost": 2, "depends": 2, "reversed": 2}


def test_examples_keep_the_first_layout_in_a_null_pair():
    items = {"parent": "p", "full": "s", "hide_peg": "s"}
    trials = {(p, 3): {"native": False, "lost": False} for p in "ps"}
    chosen, counts = refit_cases.choose(items, [3], trials)
    assert chosen == {3: ["first"]} and sum(counts.values()) == 1


def test_common_actions_require_same_reset_and_physics():
    def ep(a, states):
        return SimpleNamespace(actions=a, state_hashes=states, reset_sensor_hash="abc")

    ref = ep([1, 2], ["a", "b", "c"])
    assert refit_cases.prefix(ref, ep([1], ["a", "b"])) == 1
    assert refit_cases.prefix(ref, ep([1, 9], ["a", "b", "d"])) == 1
    assert refit_cases.prefix(ref, ref) == 2
    with pytest.raises(ValueError, match="Unmatched"):
        refit_cases.prefix(ref, ep([1, 2], ["a", "b", "d"]))
    with pytest.raises(ValueError, match="Unmatched"):
        refit_cases.prefix(ref, ep([3, 5], ["z", "b", "c"]))
