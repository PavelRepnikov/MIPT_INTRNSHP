from pathlib import Path

import pytest

from evaluator import sandbox
from report import cue_cases


def test_extremes_use_first_tie_and_ignore_unmeasured_tip_errors():
    rows = [
        {
            "stream": str(i),
            "scene": str(100 + i),
            "first_lift": "17",
            "minimum_gap_mm": gap,
            "longest_lift": length,
            "median_tip_error_mm": error,
        }
        for i, (gap, length, error) in enumerate(
            [("15", "9", ""), ("9", "11", "2.1"), ("9", "4", "10.9")]
        )
    ]
    assignments = [{**r, "file": "first", "policy": "a"} for r in rows] + [
        {**rows[1], "file": "later", "policy": "b"}
    ]
    values = cue_cases.choose(rows, assignments)
    assert [r["number"] for r in values] == [2, 2, 3, 2, 3]
    assert all(r["path"] == "first" for r in values)


def test_clip_length_and_code_are_checked(tmp_path, monkeypatch):
    data = b"# program\n"
    item = {"source": "example.py.txt", "video": "example.mp4", "policy": sandbox.identifier(data)}
    (tmp_path / item["source"]).write_bytes(data)
    (tmp_path / item["video"]).write_bytes(b"sample")
    counts = [1001, 50.05]
    monkeypatch.setattr(cue_cases.imageio_ffmpeg, "count_frames_and_secs", lambda _: counts)
    assert cue_cases.verify_media(tmp_path, item)["frames"] == 1001
    counts[0] = 1000
    with pytest.raises(ValueError, match="duration"):
        cue_cases.verify_media(tmp_path, item)
    (tmp_path / item["source"]).write_text("different")
    with pytest.raises(ValueError, match="clip source"):
        cue_cases.verify_media(tmp_path, item)


def test_examples_match_the_underlying_assignment_table():
    cases = cue_cases.selection()
    assert len({c["stream"] for c in cases}) == 5
    assert all(Path(c["path"]).parts[:2] == ("search", "ToolHang") for c in cases)
