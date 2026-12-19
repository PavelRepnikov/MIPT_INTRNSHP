import json
import zipfile
from pathlib import Path

import pytest

from guard import release, review


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    tracked = {
        *release.SUPPORT,
        *release.RAW_SUPPORT,
        "guard/index.html",
        "guard/branch.pdf",
        "guard/README.md",
        "guard/REVIEW.txt",
        "guard/evidence/notes.txt",
    }
    for folder, stages in (
        ("guard/case/evidence", ("test",)),
        ("guard/evidence", ("survey", "parents", "repairs", "test")),
    ):
        for stage in stages:
            name = f"{folder}/{stage}.json"
            packet = {"stage": stage, "parts": [{"name": f"{stage}-001.tar.xz"}]}
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**packet, "checksum": review.digest(packet)}))
            tracked.update((name, f"{folder}/{stage}-001.tar.xz"))
    for name in tracked:
        path = tmp_path / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)

    def git(cmd, *, cwd):
        assert cwd == tmp_path
        if cmd[1] == "status":
            return b""
        assert cmd[:4] == ["git", "ls-files", "-z", "--"]
        roots = cmd[4:]
        return b"".join(
            n.encode() + b"\x00"
            for n in sorted(tracked)
            if any(Path(n).is_relative_to(root) for root in roots)
        )

    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release.subprocess, "check_output", git)
    return tracked


def test_raw_zip_also_carries_the_code_to_verify_every_worker(tmp_path, checkout):
    compact = tmp_path / "review.zip"
    full = tmp_path / "journals.zip"
    release.package(compact)
    release.package(full, journals=True)
    with zipfile.ZipFile(compact) as a, zipfile.ZipFile(full) as b:
        for name in set(a.namelist()) - {"SHA256SUMS"}:
            assert b.read(name) == a.read(name)
        extra = set(b.namelist()) - set(a.namelist())
        assert extra == release.journal_files() | set(release.RAW_SUPPORT)
        assert {
            "recovery/rawcheck.py",
            "collection/__init__.py",
            "collection/__main__.py",
            "collection/pool.py",
        } <= extra
        assert "guard/evidence/notes.txt" not in b.namelist()
        assert len(release.journal_files()) == 10
        b.extractall(tmp_path / "raw")
    review.inventory(tmp_path / "raw")
    with pytest.raises(FileExistsError):
        release.package(full, journals=True)


@pytest.mark.parametrize("name", ["collection/pool.py", "guard/case/evidence/test-001.tar.xz"])
def test_missing_raw_dependency_rejects_archive_before_writing(tmp_path, checkout, name):
    checkout.remove(name)
    out = tmp_path / "incomplete.zip"
    with pytest.raises(ValueError, match="published review materials"):
        release.package(out, journals=True)
    assert not out.exists()
    release.package(tmp_path / "compact.zip")


def test_part_order_is_checked_even_if_the_index_was_resealed(tmp_path, checkout):
    path = tmp_path / "guard/evidence/test.json"
    changed = {"stage": "test", "parts": [{"name": "test-002.tar.xz"}]}
    path.write_text(json.dumps({**changed, "checksum": review.digest(changed)}))
    with pytest.raises(ValueError, match="part name"):
        list(release.paths(journals=True))
