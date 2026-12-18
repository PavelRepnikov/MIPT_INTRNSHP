from types import SimpleNamespace

import pytest

from recovery.transfer import movies


def test_first_preserved_win_and_first_clear_when_both_fits_are_absent():
    strata = [
        movies.classify({"target": x, "square": y})
        for x, y in ((1, 1), (0, 1), (0, 0), (0, 0), (1, 0))
    ]
    assert strata == ["default", "square_only", "neither", "neither", "default"]
    before = ["success", "policy_error", "policy_error", "policy_error", "success"]
    after = ["success", "truncated", "interrupted", "truncated", "success"]
    assert movies.pick(before, after, strata) == {"kept": 1, "fallback": 4}
    after[3] = "policy_timeout"
    with pytest.raises(ValueError, match="examples"):
        movies.pick(before, after, strata)


def test_labeled_two_way_alignment_preserves_one_row(tmp_path, monkeypatch):
    example = {"slot": 1}
    pair = [
        {"steps": 57, "file": "a.mp4", "outcome": "success", "fault": {}},
        {"steps": 54, "file": "b.mp4", "outcome": "success", "fault": {}},
    ]

    def run(args, *, cwd, check):
        graph = args[args.index("-filter_complex") + 1]
        assert "Perception transfer" in graph and "Main study" in graph
        assert graph.count("hstack") == 1 and "vstack" not in graph
        assert "stop=23" in graph
        (cwd / args[-1]).write_bytes(b"paired")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(movies.movies.subprocess, "run", run)
    monkeypatch.setattr(movies.imageio_ffmpeg, "count_frames_and_secs", lambda p: (78, 3.9))
    result = movies.movies.align(
        tmp_path, "pair.mp4", example, pair, True, headings=movies.HEADINGS
    )
    assert result["frames"] == 78
