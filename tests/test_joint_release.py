"""The offline review must be portable and omit unlisted local files."""

import hashlib
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from joint import release
from search import logs


def test_review_is_repeatable_and_keeps_raw_program_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "PROJECT", tmp_path)
    (tmp_path / "joint").mkdir()
    guide = Path("joint/REVIEW.txt")
    source = Path("joint/controller.py.txt")
    (tmp_path / guide).write_bytes(b"Read here\n")
    (tmp_path / source).write_bytes(b"# program  \n")
    (tmp_path / ".env").write_text("private\n")
    paths = [guide, source]
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    release.write(a, paths)
    release.write(b, paths)
    assert a.read_bytes() == b.read_bytes()
    with zipfile.ZipFile(a) as archive:
        assert archive.namelist() == ["START_HERE.txt", str(source), "SHA256SUMS"]
        assert archive.read(str(source)) == (tmp_path / source).read_bytes()
        for row in archive.read("SHA256SUMS").decode().splitlines():
            digest, name = row.split("  ")
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
    with pytest.raises(FileExistsError):
        release.write(a, [guide])
    assert a.read_bytes() == b.read_bytes()


def test_no_partial_archive_for_private_missing_or_aliased_files(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "PROJECT", tmp_path)
    (tmp_path / ".env").write_text("secret")
    (tmp_path / "alias.txt").symlink_to(tmp_path / ".env")
    (tmp_path / "log.txt").write_text("DEEPSEEK_" + "API_KEY=" + "private")
    (tmp_path / "input.txt").write_text("safe")
    target = tmp_path / "result.zip"
    for path in (".env", "alias.txt", "log.txt", "../input.txt", "missing", "input.txt"):
        with pytest.raises(ValueError):
            release.write(target, [Path("input.txt"), Path(path)])
        assert not target.exists()


def test_review_includes_dynamic_clips_and_only_declared_journal_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "PROJECT", tmp_path)
    names = {
        "joint/index.html",
        "joint/joint.tex",
        "joint/joint.pdf",
        "joint/check.py",
        "joint/REVIEW.txt",
        "joint/results/test.csv",
        "joint/videos/clip.mp4",
        "joint/videos/index.json",
        "joint/videos/unused.mp4",
        "other/input.py",
    }
    (tmp_path / "joint/videos").mkdir(parents=True)
    (tmp_path / "joint/index.html").write_text('<a href="results/test.csv">test</a>')
    logs.write(tmp_path / "joint/videos/index.json", {"videos": {"a": {"file": "clip.mp4"}}})
    for key, prefix in [
        ("design", "joint"),
        ("route", "joint/route"),
        ("aperture", "joint/aperture"),
        ("pace", "joint/pace"),
        ("once", "joint/aperture/schedule"),
    ]:
        folder = tmp_path / prefix
        study = SimpleNamespace(
            HERE=folder,
            LOCK=folder / "registration.json",
            RECEIPTS={"search": folder / "chosen.json"},
            STAGES=["search"],
        )
        monkeypatch.setattr(release, key, study)
        (folder / "evidence").mkdir(parents=True)
        logs.write(study.LOCK, {"inputs": {"other/input.py": "hash"}})
        logs.write(
            folder / "evidence/search.json",
            {"stage": "search", "parts": [{"name": "search-001.tar.xz"}]},
        )
        for name in (
            "registration.json",
            "chosen.json",
            "evidence/search.json",
            "evidence/search-001.tar.xz",
            "evidence/unused.tar.xz",
        ):
            names.add(f"{prefix}/{name}")
    monkeypatch.setattr(
        release.subprocess, "check_output", lambda *a, **k: "\0".join(sorted(names)).encode()
    )
    small = set(release.members(raw=False))
    large = set(release.members(raw=True))
    assert {
        Path("joint/videos/clip.mp4"),
        Path("joint/results/test.csv"),
        Path("other/input.py"),
    } <= small
    assert all("evidence" not in p.parts for p in small)
    assert not any("unused" in p.name for p in large)
    assert small < large and len(large) == len(small) + 10
    pickup = tmp_path / "joint/grip"
    (pickup / "videos").mkdir(parents=True)
    (pickup / "index.html").write_text(
        '<a href="grip.pdf">Paper</a><a href="results/test.csv">Pairs</a>'
    )
    logs.write(pickup / "videos/index.json", {"videos": {"a": {"file": "comparison.mp4"}}})
    logs.write(pickup / "registration.json", {"inputs": {}})
    monkeypatch.setattr(
        release,
        "grip",
        SimpleNamespace(
            HERE=pickup,
            LOCK=pickup / "registration.json",
            RECEIPTS={},
            STAGES=[],
        ),
    )
    required = {
        "index.html",
        "registration.json",
        "grip.pdf",
        "grip.tex",
        "videos/index.json",
        "videos/comparison.mp4",
        "results/test.csv",
    }
    new_paths = {Path("joint/grip") / p for p in required}
    names.update(str(p) for p in new_paths)
    assert set(release.members(raw=False)) == small | new_paths
    fields = pickup / "ablation"
    fields.mkdir()
    logs.write(fields / "registration.json", {"inputs": {}})
    monkeypatch.setattr(
        release,
        "ablate",
        SimpleNamespace(
            HERE=fields,
            LOCK=fields / "registration.json",
            RECEIPTS={"assessment": fields / "assessment.json"},
            STAGES=[],
        ),
    )
    checks = {Path("joint/grip/ablation") / p for p in ("registration.json", "assessment.json")}
    names.update(str(p) for p in checks)
    assert set(release.members(raw=False)) == small | new_paths | checks
    names.remove("joint/route/evidence/search-001.tar.xz")
    with pytest.raises(ValueError, match="published review files"):
        release.members(raw=True)
