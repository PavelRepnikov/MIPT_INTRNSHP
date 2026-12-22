import shutil
from pathlib import Path

import pytest

from lessons import history, release
from scripts.sync_docs import Viewer, markdown


@pytest.mark.skipif(
    not shutil.which("cmark-gfm") or not (release.plan.PROJECT / ".git").exists(),
    reason="checking published links requires a Git checkout and cmark-gfm",
)
def test_offline_review_includes_direct_links_from_the_pilot_guides():
    files = set(release.members())
    guides = {Path("START_HERE.md"), Path("references/DISCOVERY_RU.md")}
    guides.update(p for p in files if p.parent == Path("lessons") and p.suffix == ".md")
    assert Path("lessons/README.md") in guides
    for guide in sorted(guides):
        assert guide in files
        page = markdown(release.package.member(guide)).decode()
        missing = Viewer(guide, page).links - files
        assert not missing, (guide, missing)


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
