from pathlib import Path

import pytest

from intent import release


@pytest.mark.parametrize("name", ["../.env", "../runs/file.csv", "../discovery/other.md"])
def test_review_does_not_follow_unrelated_links(name, monkeypatch):
    html = f'<a href="{name}">example</a>'.encode()
    monkeypatch.setattr(release.package, "member", lambda path: html)
    with pytest.raises(ValueError, match="only linked studies"):
        release.members()


@pytest.mark.parametrize("name", ["evidence/private.json", "other.txt", "movies/other.mp4"])
def test_review_only_allows_named_materials(name, monkeypatch):
    html = f'<a href="{name}">example</a>'.encode()
    monkeypatch.setattr(release.package, "member", lambda path: html)
    monkeypatch.setattr(release.previous, "members", list)
    monkeypatch.setattr(release, "recordings", list)
    monkeypatch.setattr(release, "tables", list)
    with pytest.raises(ValueError, match="only named"):
        release.members()


def test_extra_movie_does_not_bypass_index(monkeypatch):
    monkeypatch.setattr(release.package, "member", lambda path: b'<a href="intent.pdf">paper</a>')
    monkeypatch.setattr(release, "recordings", lambda: [Path("intent/movies/extra.mp4")])
    with pytest.raises(ValueError, match="every movie"):
        release.members()


def test_review_needs_clean_tracked_sources(monkeypatch):
    monkeypatch.setattr(release.package, "member", lambda path: b'<a href="intent.pdf">paper</a>')
    monkeypatch.setattr(release.previous, "members", list)
    monkeypatch.setattr(release, "recordings", list)
    monkeypatch.setattr(release, "tables", list)
    monkeypatch.setattr(release.previous.earlier, "tracked", set)
    with pytest.raises(ValueError, match="unpublished review file"):
        release.members()
