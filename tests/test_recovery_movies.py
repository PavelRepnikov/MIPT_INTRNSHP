from types import SimpleNamespace

import pytest

from recovery import movies


def test_captions_only_use_trusted_names():
    item = {"outcome": "policy_error", "fault": {"exception": "KeyError", "line": 44}}
    assert movies.label(item)[0] == "KeyError on line 44"
    item["fault"]["exception"] = "user controlled text"
    assert movies.label(item)[0] == "Policy exception"
    item["outcome"] = "unavailable"
    with pytest.raises(ValueError):
        movies.label(item)


def test_zero_command_parent_is_aligned_to_reset(tmp_path, monkeypatch):
    example = {"slot": 2, "gate": "adopt", "arm": "context"}
    frames = 21 + 63
    pair = [
        {"steps": 0, "file": "parent.mp4", "outcome": "policy_error", "fault": {}},
        {"steps": 63, "file": "revision.mp4", "outcome": "success", "fault": {}},
    ]

    def run(args, *, cwd, check):
        assert check and cwd == tmp_path
        filters = args[args.index("-filter_complex") + 1]
        assert "stop=83" in filters and "stop=20" in filters
        assert "Inserted after 63 commands" in filters and "Final frame held" in filters
        (cwd / args[-1]).write_bytes(b"paired")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(movies.subprocess, "run", run)
    monkeypatch.setattr(
        movies.imageio_ffmpeg, "count_frames_and_secs", lambda _: (frames, frames / 20)
    )
    assert movies.align(tmp_path, "both.mp4", example, pair, True)["frames"] == frames
    frames -= 1
    with pytest.raises(ValueError):
        movies.align(tmp_path, "both.mp4", example, pair, False)
