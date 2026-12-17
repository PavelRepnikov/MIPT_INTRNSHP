"""A prototype note can only describe public movement during consecutive placement commands."""

from dataclasses import replace

import pytest

from wrist.capture import PLACE
from wrist.tip_note import Window, message, observe

PUSH = [0.12, 0, 0, 0, 0, 0, 0]


def example(tool, tip):
    return {
        "axis": [1.0, 0.0, 0.0],
        "radius": 17,
        "frames": [
            [x, [1, 0, 0], [t, 0, 0] if t is not None else None]
            for x, t in zip(tool, tip, strict=True)
        ],
    }


def test_only_consecutive_placement_commands_in_a_public_window():
    raw = example(range(0, 16, 2), [2.4] * 8)
    raw.update(seed=343444444, score="success", reference="PRIVATE")
    during = observe(raw, [PLACE, 0] + [PLACE] * 5, [PUSH] * 7)
    assert during == Window("tip", 7, 0.0)
    assert observe(raw, [PLACE] * 3 + [0] + [PLACE] * 3, [PUSH] * 7) == Window("short")
    content = message([Window("short"), during] + [Window("no_attempt")] * 6)
    assert all(v not in content for v in ("343444444", "success", "PRIVATE"))
    assert content.endswith("[short] [7 tip 0.0]" + " [no_attempt]" * 6)


def test_asymmetric_advance_and_distinct_tool_fallbacks():
    motion = [0, 2, 4, 6, 8, 10]
    fixed = [1] * 6

    def read(tool, tip):
        return observe(example(tool, tip), [PLACE] * 5, [PUSH] * 5)

    assert read(fixed, motion) == Window("no_flag")
    assert read(motion, fixed) == Window("tip", 5, 0.0)
    assert read(fixed, [None] + motion[1:]) == Window("tool/grip", 5, 0.0)
    assert read(fixed, motion[:-1] + [None]) == Window("tool/wrist", 5, 0.0)
    assert read(motion, fixed[:-1] + [None]) == Window("no_flag")


def test_missing_estimates_never_become_zero_motion():
    blind = {"axis": None, "radius": None, "frames": [None] * 6}
    assert observe(blind, [PLACE] * 5, [PUSH] * 5) == Window("no_tip")
    assert message([Window("no_tip")] * 8) == ""
    with pytest.raises(ValueError, match="panel"):
        message([Window("no_tip")] * 7)
    with pytest.raises(ValueError, match="one phase"):
        observe(blind, [PLACE] * 4, [PUSH] * 5)


def test_disallow_free_text_and_out_of_range_fields_even_when_no_note_is_sent():
    good = Window("tip", 17, 3.2)
    for value in (
        replace(good, end=True),
        replace(good, end=4),
        replace(good, end=101),
        replace(good, mm=float("nan")),
        replace(good, mm=-0.1),
        replace(good, mm=5.1),
        replace(good, source="no_tip"),
        Window("outcome"),
        Window("tip"),
        "trial",
    ):
        with pytest.raises(ValueError):
            message([value] + [Window("no_place")] * 7)
