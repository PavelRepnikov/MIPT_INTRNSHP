from pathlib import Path

import pytest

from lessons import history, release


def test_selections_and_test_require_separate_commits(monkeypatch):
    stamp = {"registration": "1"}
    for i, group in enumerate(
        (item for batch in history.milestones().values() for item in batch), start=2
    ):
        for name in group:
            stamp[name.stem] = str(i)
    monkeypatch.setattr(history.plan, "verify", lambda: {"code_revision": "0"})
    monkeypatch.setattr(history.register, "publication", lambda path: stamp[path.stem])
    monkeypatch.setattr(history.register, "git", lambda op, a, b: min(a, b).encode())
    assert history.verify()["test"] == stamp["test"]
    stamp["choices"] = stamp["test"]
    with pytest.raises(ValueError):
        history.verify("validation")
    stamp["validation"] = stamp["test"]
    with pytest.raises(ValueError):
        history.verify("test")


def test_portable_review_rejects_unrelated_or_unpublished_inputs(monkeypatch):
    def html(link):
        return f'<a href="{link}">test</a>'.encode()

    monkeypatch.setattr(release.earlier, "members", list)
    monkeypatch.setattr(release.package, "member", lambda name: html("../runs/unrelated.csv"))
    with pytest.raises(ValueError, match="only local"):
        release.members()
    monkeypatch.setattr(release.package, "member", lambda name: html("unpublished.csv"))
    monkeypatch.setattr(release.logs, "read", lambda path: {"movies": []})
    monkeypatch.setattr(release.earlier, "tracked", lambda: {Path("lessons/index.html")})
    with pytest.raises(ValueError, match="unpublished review file"):
        release.members()
