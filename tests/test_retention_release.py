"""Verify the reader's fixed inventory, including portable direct links."""

import shutil
from pathlib import Path

import pytest

from retention import release
from scripts.sync_docs import Viewer, markdown


@pytest.mark.parametrize(
    "name",
    ["../.env", "../runs/test.json", "evidence/part.tar.xz", "movies/other.mp4"],
)
def test_a_link_does_not_grant_publication(monkeypatch, name):
    html = f'<a href="{name}">open</a>'.encode()
    monkeypatch.setattr(release.package, "member", lambda path: html)
    monkeypatch.setattr(release, "recorded", list)
    with pytest.raises(ValueError, match="only named viewer files"):
        release.members()


def test_link_to_every_recording_and_publication_are_required(monkeypatch):
    html = b'<a href="retention.pdf">paper</a>'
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
    assert {base / "replay" / (key + ".jsonl.xz") for key in ("physics", "policy")} <= files
    assert {base / "missing/attempt-01.json", base / "faults/episodes.csv"} <= files
    for guide in sorted(guides):
        links = Viewer(guide, markdown(release.package.member(guide)).decode()).links
        assert not links - files, (guide, links - files)
