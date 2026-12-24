"""Verify the reader's fixed inventory, including portable direct links."""

import shutil
from pathlib import Path

import pytest

from contrast import release
from scripts.sync_docs import Viewer, markdown


@pytest.mark.parametrize(
    "name",
    ["../.env", "../runs/test.json", "evidence/part.tar.xz", "movies/other.mp4"],
)
def test_a_link_does_not_grant_publication(monkeypatch, name):
    html = f'<a href="{name}">open</a>'.encode()
    monkeypatch.setattr(release, "repeats", list)
    monkeypatch.setattr(release.package, "member", lambda path: html)
    monkeypatch.setattr(release, "recorded", list)
    with pytest.raises(ValueError, match="only named viewer files"):
        release.members()


def test_direct_links_work_for_still_frames_without_a_video_decoder():
    data = {"movies": {"clips": {"a": {"name": "a"}, "b": {"name": "b"}}}}
    page = release.BASE / "index.html"
    assert Viewer(page, release.view.gallery(data)).links == {
        release.BASE / f"movies/{name}.{ext}" for name in "ab" for ext in ("mp4", "png")
    }


def test_link_to_every_recording_and_publication_are_required(monkeypatch):
    html = b'<a href="contrast.pdf">paper</a>'
    monkeypatch.setattr(release, "repeats", list)
    monkeypatch.setattr(release.package, "member", lambda path: html)
    monkeypatch.setattr(release, "recorded", lambda: [release.BASE / "movies/a.mp4"])
    with pytest.raises(ValueError, match="every video"):
        release.members()
    monkeypatch.setattr(release, "recorded", list)
    monkeypatch.setattr(release, "tracked", set)
    with pytest.raises(ValueError, match="publication required"):
        release.members()


@pytest.mark.skipif(
    not shutil.which("cmark-gfm") or not (release.plan.PROJECT / ".git").exists(),
    reason="checking published links requires a Git checkout and cmark-gfm",
)
def test_small_reader_includes_direct_links_from_every_guide():
    base = release.BASE
    files = set(release.members())
    guides = {base / (key + ".md") for key in release.GUIDES}
    assert guides == {
        path for path in release.tracked() if path.parent == base and path.suffix == ".md"
    }
    assert {path for path in files if base not in path.parents} == set(map(Path, release.CONTEXT))
    assert all(base / "evidence" not in p.parents for p in files)
    assert {base / "replay" / (key + "-001.jsonl.xz") for key in ("physics", "policy")} <= files
    assert {
        base / "preference.json",
        base / "results/maps.json",
        base / "cap/episode.mp4",
        base / "cap/manifest.json",
        base / "results/refit_records.json.xz",
        base / "results/gripper.json",
        base / "results/tracking.csv",
        base / "tracking.py",
        base / "results/decode_models.json",
        base / "results/decode_predictions.csv",
        base / "results/decode_scores.csv",
        base / "results/decode_controls.csv",
        base / "results/targets.csv",
        base / "plots/transfer.png",
        base / "decode.py",
        base / "transfer.py",
        base / "results/availability_cost.csv",
        Path("evaluator/vision/peg.py"),
        Path("retention/check.py"),
    } <= files
    index = base / "index.html"
    published = Viewer(index, release.package.member(index).decode()).links
    for guide in sorted(guides):
        links = Viewer(guide, markdown(release.package.member(guide)).decode()).links
        assert not links - files, (guide, links - files)
        # The documentation mirror copies data linked by the viewer.
        for table in links:
            if base in table.parents and table.suffix in {".json", ".csv"}:
                assert table in published, (guide, table)


def test_only_ordered_replay_shards_are_permitted(monkeypatch):
    stamp = {"binding": {"mode": "physics"}, "parts": [{"name": "../foreign.xz"}]}
    monkeypatch.setattr(release.logs, "read", lambda path: stamp)
    with pytest.raises(ValueError, match="known repeat filename"):
        list(release.repeats())
