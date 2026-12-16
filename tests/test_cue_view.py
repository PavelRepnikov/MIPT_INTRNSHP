import pytest

from report.cue_view import intervals, program_detections, trace


def test_inclusive_intervals_preserve_singletons_and_last_tick():
    assert intervals([False, True, False, True, True]) == [[1, 1], [3, 4]]
    assert intervals([True] * 5) == [[0, 4]]
    assert not intervals([False, False])
    assert not intervals([])


def test_timeline_rejects_misaligned_replays():
    record = {
        "samples": [
            [False, False, 0, False, False, True, None, None, 0.6],
            [True, True, 6, True, False, False, 126.73, 2.1, None],
        ],
        "diagnosis": {"reason": "no_retained_lift"},
    }
    cues = {
        "diagnosis": record["diagnosis"],
        "positive": [1],
        "monitor": {"events": {}},
        "strict": None,
        "checks": [[1, 1, True]],
    }
    sample = trace(record, cues)
    assert sample["tracks"]["has_rim"] == [[0, 0]]
    assert sample["samples"]["tip_error_mm"] == [[1, 2.1]]
    assert sample["cues"]["tentative"] is None
    for replacement in ({"positive": []}, {"checks": []}, {"diagnosis": {}}):
        with pytest.raises(ValueError, match="two independent"):
            trace(record, {**cues, **replacement})


def test_public_signal_counts_keep_repeated_programs_and_exclude_false_alarms():
    programs = [
        {"policy": "p", "lift": "2"},
        {"policy": "p", "lift": "2"},
        {"policy": "q", "lift": "0"},
    ]
    panel = [
        {"policy": "p", "scene": "0", "tentative": "0", "frame": "True"},
        {"policy": "p", "scene": "1", "tentative": "", "frame": "True"},
        {"policy": "q", "scene": "0", "tentative": "10", "frame": "False"},
    ]
    assert [r["detected"] for r in program_detections(programs, panel)] == [1, 1, 0]
    with pytest.raises(ValueError, match="single execution"):
        program_detections(programs, panel + panel)
    with pytest.raises(ValueError, match="panel sources"):
        program_detections(programs, panel[:-1])
    with pytest.raises(ValueError, match="matched frame lifts"):
        program_detections(programs, panel[1:])
