import pytest

from guard import exposure


def trial(outcome, *, scene=123, motion="a"):
    return {"scene": scene, "outcome": outcome, "motion": motion, "lifted": None, "entered": None}


def test_one_layout_can_have_multiple_winners_and_a_common_fault():
    first = trial("policy_error")
    won = trial("success", scene=456, motion="b")
    missed = trial("truncated", scene=456, motion="c")
    groups = []
    for slot in (1, 2, 3):
        roles = {key: [first, won if slot != 3 else missed] for key in exposure.LABELS}
        roles["open"] = [first, won]
        roles["focused"][0] = dict(first, outcome="truncated", motion="d", lifted=0)
        groups.append((slot, roles))
    evidence = exposure.patterns(groups, {123: "neither", 456: "both"})
    assert evidence["same_motion_on_every_start"]["parent"] == [[1, 2]]
    assert evidence["same_motion_on_every_start"]["open"] == [[1, 2, 3]]
    assert evidence["layouts"]["neither"]["all_fault"] == 1
    assert evidence["layouts"]["neither"]["original_faults"] == 3
    assert evidence["layouts"]["neither"]["focused_lift_on_original_faults"] == 3
    assert evidence["layouts"]["both"]["any_win_parent"] == 1
    assert evidence["layouts"]["both"]["any_win_open"] == 1
    (event,) = evidence["changed_winners"]
    assert (event["index"], event["scene"]) == (2, 456)
    assert event["winners"]["open"] == [1, 2, 3]
    assert event["winners"]["focused"] == [1, 2]


@pytest.mark.parametrize("change", [{"outcome": "interrupted"}, {"scene": 345}])
def test_bad_event_pairing_is_rejected(change):
    group = {k: [trial("truncated")] for k in exposure.LABELS}
    group["post"][0].update(change)
    with pytest.raises(ValueError, match="complete paired"):
        exposure.patterns([(2, group)], {123: "both"})


def test_one_based_first_change_handles_different_stopping_points():
    assert exposure.first_difference([], []) is None
    assert exposure.first_difference(["u"], ["u"]) is None
    assert exposure.first_difference([], ["u"]) == 1
    assert exposure.first_difference(["u", "v"], ["u"]) == 2
    assert exposure.first_difference(["u", "v"], ["u", "w", "r"]) == 2
