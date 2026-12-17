"""An agent can change placement commands only inside a single placement phase."""

import pytest

from wrist import opportunity as study
from wrist.capture import PLACE

PUSH = [0.1, 0, 0, 0, 0, 0, 0]
TIP = [0, 0, 0]


def series(driver, *, visible=True, fallback=False, effort=True, advance=1):
    public = {
        "frames": [
            [advance * i, TIP if visible else None, TIP if visible and not fallback else None]
            for i in range(len(driver) + 1)
        ],
        "axis": [1, 0, 0],
        "radius": 20,
    }
    return study.observe(public, driver, [PUSH if effort else [0] * 7] * len(driver))


def test_after_placement_can_include_a_later_cycle():
    phases = [1, 2, PLACE, 0, 1, 2] + [PLACE] * 5
    start, after, r = series(phases)
    assert (start, after) == (0, 2)
    assert r == study.Reading("wrist", 11, 5)
    assert series(phases[:-1])[2] == study.Reading("short")
    assert series([PLACE] * 5, fallback=True)[2] == study.Reading("fallback", 5, 5)
    assert series([PLACE] + [1] * 5)[2] == study.Reading("short")


def test_no_warning_never_becomes_a_zero_distance():
    assert series([1] * 5) == (0, None, study.Reading("no_place"))
    assert series([PLACE] * 5, visible=False)[2] == study.Reading("no_tip")
    assert series([PLACE] * 5, effort=False)[2] == study.Reading("no_attempt")
    assert series([PLACE] * 6, advance=2)[2] == study.Reading("no_flag")
    assert study.message([study.Reading("no_flag")] * 8) == ""
    with pytest.raises(ValueError):
        study.observe({}, [], [PUSH])


def test_hints_accept_only_eight_bounded_public_readings():
    start = study.Reading("wrist", 70, 1.35)
    panel = [start] + [study.Reading("no_place")] * 7
    text = study.message(panel)
    assert "[70 wrist 1.4] [no_place]" in text
    assert text.count("[no_place]") == 7
    assert not any(token in text.lower() for token in ("scene", "policy", "seed", "success"))
    with pytest.raises(ValueError):
        study.message(panel[:-1])
    for wrong in (
        {"reason": "wrist"},
        study.Reading("secret"),
        study.Reading("wrist", 4, 0),
        study.Reading("fallback", 101, 0),
        study.Reading("wrist", 5, float("nan")),
        study.Reading("wrist", 5, 5.01),
        study.Reading("no_tip", 70, 0),
    ):
        with pytest.raises(ValueError):
            study.message([wrong] + panel[1:])


def test_multiple_edits_on_one_job_do_not_create_independent_exposure():
    row = {"job": "a", "anywhere": 3, "after": 3, "editable": 1}
    totals = study.summarize([row, row, {**row, "editable": 2}, {**row, "job": "b", "editable": 0}])
    assert totals["n"] == 4 and totals["editable"] == 3 and totals["recurring"] == 1
    assert totals["searches_with_an_edit"] == 2
    assert totals["searches_with_warning"] == totals["searches_with_recurrence"] == 1
