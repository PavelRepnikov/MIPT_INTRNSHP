"""Travel comparisons must use a consistent coordinate source for an entire interval."""

import pytest

from wrist import tip_motion, trajectory
from wrist.capture import PLACE

PUSH = [0.1, 0, 0, 0, 0, 0, 0]
CASE = {"scene": "2", "policy": "a", "outcome": "success"}
AXIS = [1.0, 0.0, 0.0]


def packet(tool, visible, actual):
    return {
        "public": {
            "axis": AXIS,
            "radius": 20.0,
            "frames": [
                [x, [0, 0, 0], [p, 0, 0] if p is not None else None]
                for x, p in zip(tool, visible, strict=True)
            ],
        },
        "reference": {"axis": AXIS, "radius": 20.0, "tip": [[p, 0, 0] for p in actual]},
    }


def test_continuous_tip_and_tool_can_disagree_in_both_directions():
    moved = list(range(0, 12, 2))
    still = [0] * 6
    new = trajectory.episode(CASE, packet(moved, still, still), [PUSH] * 5)
    assert new["tool_start"] is None and new["updated_start"] == 0
    assert new["updated_match"] and new["best_stage"] == "travel"
    assert new["travel_source"] == "tip"
    lost = trajectory.episode({**CASE, "policy": "b"}, packet(still, moved, still), [PUSH] * 5)
    assert lost["tool_match"] and not lost["updated_match"]
    assert lost["travel_source"] == "absent"
    s = trajectory.summarize([new, lost])
    assert s["gained"] == s["lost"] == s["more"] == s["fewer"] == 1
    assert (
        s["updated"]
        == s["tool"]
        == {"flags": 1, "correct": 1, "precision": 1, "coverage": 0.5, "any": 1, "wins": 1}
    )


@pytest.mark.parametrize("index", range(6))
def test_even_one_missing_fit_keeps_the_entire_tool_comparison(index):
    visible = list(range(0, 12, 2))
    visible[index] = None
    data = packet(range(6), visible, [0] * 6)
    old, new = tip_motion.excursions(data["public"], [PUSH] * 5)
    assert old[0][-1] == 5
    assert new[0] == ("tool", 5)
    row = trajectory.episode(CASE, data, [PUSH] * 5)
    assert row["tool_match"] == row["updated_match"] == 1


def test_retreat_and_late_coincidence_do_not_change_first_warning():
    # Tool and fitted tip first move >5 mm, then stop. True tip stops one step later.
    motion = [0, 7, 0, 0, 0, 0, 0, 0]
    q = packet(motion, motion, [0, 0, 7, 7, 7, 7, 7, 7])
    trial = trajectory.episode(CASE, q, [PUSH] * 7)
    assert trial["first_event"] == 2
    for name in ("tool", "updated"):
        assert trial[name + "_start"] == 1
        assert trial[name + "_match"] == 0
        assert trial[name + "_any"] == 1
    assert trial["best_stage"] == "match"


def test_an_event_may_have_no_public_opening_or_no_valid_estimate():
    data = packet([0] * 6, [0] * 6, [0] * 6)
    for r in data["public"]["frames"]:
        r[1] = r[2] = None
    assert trajectory.episode(CASE, data, [PUSH] * 5)["best_stage"] == "hold"
    data["public"] = {"axis": None, "radius": None, "frames": [None] * 6}
    row = trajectory.episode(CASE, data, [PUSH] * 5)
    assert row["best_stage"] == "opening"
    assert trajectory.summarize([row])["updated"]["precision"] is None


def test_absent_short_events_and_place_boundary():
    data = packet([0] * 5, [0] * 5, [0] * 5)
    r = trajectory.episode(CASE, data, [PUSH] * 4)
    assert r["best_stage"] == "absent" and r["first_event"] is None
    assert trajectory.summarize([r])["tool"]["coverage"] is None
    phases = [PLACE, 0] + [PLACE] * 5
    assert not trajectory.in_placement({0, 1}, phases)
    assert trajectory.in_placement({0, 1, 2}, phases)


def test_wrong_estimated_axis_is_separate_from_insufficient_tool_motion():
    data = packet([0] * 6, [0] * 6, [0] * 6)
    data["public"]["axis"] = [0.0, 1.0, 0.0]
    assert trajectory.episode(CASE, data, [PUSH] * 5)["best_stage"] == "command"
    data["public"]["frames"][0][2] = [0, 50, 0]
    assert trajectory.episode(CASE, data, [PUSH] * 5)["best_stage"] == "vicinity"


def test_public_table_check_rejects_late_or_missing_matches():
    from wrist.trajectory_tables import parse

    q = packet([0] * 6, [0] * 6, [0] * 6)
    row = trajectory.episode(CASE, q, [PUSH] * 5)
    fields = {k: str(v) if v is not None else "" for k, v in row.items()}
    assert parse(fields.copy()) == row
    for key, value in (
        ("tool_match", "0"),
        ("tool_start", "1"),
        ("updated_start", ""),
        ("best_stage", "opening"),
        ("first_event", ""),
        ("travel_source", "absent"),
    ):
        with pytest.raises(ValueError):
            parse({**fields, key: value})
