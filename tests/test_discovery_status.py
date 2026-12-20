"""Read-only progress reporting with no generated source or assessment scores in output."""

import json

import pytest

from discovery import lab, status
from search import logs


def test_snapshot_includes_unanswered_reservations_and_never_opens_episodes(tmp_path):
    series = lab.Experiment(("peg",), seed=12, mode="local")
    manifest = lab.describe(series)
    logs.write(tmp_path / "manifest.json", manifest)
    for i, name in enumerate(manifest["slots"][:3]):
        folder = tmp_path / "requests" / name
        folder.mkdir(parents=True)
        request = {"slot": name, "prompt": "private text"}
        logs.write(folder / "request.json", request)
        if i < 2:
            text = {"source": "opaque source", "input_tokens": 17, "output_tokens": 11}
            logs.write(
                folder / "response.json",
                {
                    "request": logs.digest(request),
                    "generation": text if i == 0 else None,
                },
            )
    (tmp_path / "PAUSE").touch()
    seed = tmp_path / "prefix/peg/episodes/10"
    seed.mkdir(parents=True)
    (seed / "unfinished.json").write_text("deliberately unreadable")
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    report = status.inspect(tmp_path)
    assert report["pause_requested"] and report["budget"] == {
        "limit": 6,
        "reserved": 3,
        "remaining": 3,
        "replies": 1,
        "missing": 1,
        "unresolved": 1,
        "input_tokens": 17,
        "output_tokens": 11,
        "latest": "peg-prefix-03",
    }
    assert report["stages"][0]["reservations"] == 1
    assert {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")} == before
    sealed = {"summary": {"distinct": 14}, "data": {"sensitive": "never print"}}
    logs.write(tmp_path / "prefix/peg/seal.json", sealed)
    report = status.inspect(tmp_path)
    assert report["stages"][0]["reservations"] == 14
    output = json.dumps(report) + status.format_report(report)
    for value in ("private text", "opaque source", "sensitive", "never print"):
        assert value not in output
    assert "3/6" in output and "14 (sealed)" in output


def test_pilot_count_and_rejection_of_unknown_slots_or_mismatched_response(tmp_path):
    with pytest.raises(ValueError):
        status.inspect(tmp_path / "missing")
    assert status.inspect(tmp_path)["budget"]["remaining"] == 60
    slot = tmp_path / "requests/peg-prefix-01"
    slot.mkdir(parents=True)
    logs.write(slot / "request.json", {"slot": slot.name})
    logs.write(slot / "response.json", {"request": "wrong", "generation": None})
    with pytest.raises(ValueError, match="response binding"):
        status.inspect(tmp_path)
    slot.rename(slot.parent / "unexpected-slot")
    with pytest.raises(ValueError, match="known request"):
        status.inspect(tmp_path)
