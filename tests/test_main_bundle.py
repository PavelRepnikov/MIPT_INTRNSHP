"""Lossless and safe publication of sealed study journals."""

import hashlib
import io
import tarfile

import pytest

from report import bundle
from search import logs
from study import rehearsal, workflow


def sample(root):
    root.mkdir()
    logs.write(root / "manifest.json", {"identity": {"plan": rehearsal.plan(), "id": rehearsal.ID}})
    logs.write(root / "selection.json", {"programs": {}})
    for stage in workflow.STAGES:
        main = root / stage
        side = root / "dispatch" / stage
        side.mkdir(parents=True)
        main.mkdir()
        state = {"head": "a", "count": 1, "pending": None}
        logs.write(main / "cursor.json", state)
        logs.write(main / "seal.json", {**state, "summary": "test"})
        logs.write(side / "implementation.json", {"width": 8})
        path = main / "PegInsertionSide-v1" / "starts" / "23.bin"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"synthetic frame")
    program = (
        root / "search" / "PegInsertionSide-v1" / "1116" / "phase" / "slots" / "0003" / "program.py"
    )
    program.parent.mkdir(parents=True)
    program.write_text("raise AssertionError('data only')\n")
    return program


def hashes(path):
    return {
        f.relative_to(path): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in path.rglob("*")
        if f.is_file()
    }


def test_deterministic_multivolume_roundtrip(tmp_path, monkeypatch):
    root = tmp_path / "original"
    program = sample(root)
    dest = tmp_path / "copy"
    a, b = tmp_path / "bundle-a", tmp_path / "bundle-b"
    monkeypatch.setattr(bundle, "BATCH", 100)
    for folder in (a, b):
        for stage in workflow.STAGES:
            assert bundle.pack(root, stage, folder)["parts"] > 1
    assert hashes(a) == hashes(b)
    expected = bundle.check(a, against=root)
    assert bundle.restore(a, dest) == expected
    assert hashes(root) == hashes(dest)
    with pytest.raises(FileExistsError):
        bundle.restore(a, dest)
    with pytest.raises(FileExistsError):
        bundle.pack(root, "search", a)
    program.write_text("different")
    with pytest.raises(ValueError, match="Different local"):
        bundle.check(a, against=root)
    part = a / "validation-001.tar.xz"
    part.write_bytes(part.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Different archive"):
        bundle.restore(a, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize(
    "name",
    [
        "../file",
        "/tmp/test",
        "manifest.json/../hi",
        "search/../manifest.json",
        ".env",
        "search/ToolHang/1/phase/slots/0001/key.py",
        "search/ToolHang/1/phase/slots/0001/.env",
        "test/ProceduralKits-v1/2/fresh/1.json",
        "dispatch/search/implementation.py",
    ],
)
def test_path_allowlist(name):
    assert not bundle.allowed("search", name)


def test_refuse_private_input_and_symlinks(tmp_path):
    root = tmp_path / "work"
    program = sample(root)
    program.write_text("DEEPSEEK_" + "API_KEY" + "=example")
    with pytest.raises(ValueError, match="private"):
        bundle.pack(root, "search", tmp_path / "archive")
    link = program.with_name("request.json")
    link.symlink_to(program)
    with pytest.raises(ValueError, match="link"):
        bundle.pack(root, "search", tmp_path / "archive")


def test_reject_unsealed_stage(tmp_path):
    root = tmp_path / "work"
    sample(root)
    logs.write(root / "test" / "cursor.json", {"head": "a", "count": 1, "pending": "other"})
    with pytest.raises(ValueError, match="Unsealed"):
        bundle.pack(root, "test", tmp_path / "archive")


@pytest.mark.parametrize("kind", ["symlink", "duplicate", "traversal"])
def test_malicious_tar_member_cannot_be_extracted(tmp_path, kind):
    path = tmp_path / "search-001.tar.xz"
    with tarfile.open(path, "w:xz") as tar:
        info = tarfile.TarInfo("../outside" if kind == "traversal" else "manifest.json")
        if kind == "symlink":
            info.type = tarfile.SYMTYPE
            info.linkname = "../outside"
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
        if kind == "duplicate":
            tar.addfile(info, io.BytesIO(b"y"))
    data = {
        "name": path.name,
        "files": 2,
        "bytes": 2,
        "compressed": path.stat().st_size,
        "sha256": bundle._digest(path),
    }
    with pytest.raises(ValueError, match="Unsafe"):
        bundle._read(tmp_path, "search", data, set(), tmp_path / "new", None)
    assert not (tmp_path / "outside").exists()


def test_transfer_archive_matches_frozen_plan_and_only_the_development_stage(tmp_path):
    from report import portability_plan

    root = tmp_path / "source"
    stage = root / "development"
    stage.mkdir(parents=True)
    identity = {"id": portability_plan.ID, "plan": logs.read(portability_plan.PLAN)}
    logs.write(root / "manifest.json", {"identity": identity})
    cursor = {"head": "sample", "count": 1, "pending": None}
    logs.write(stage / "cursor.json", cursor)
    logs.write(stage / "seal.json", cursor)
    path = stage / "PegInsertionSide-v1" / "202724" / "phase" / "9" / "123.json"
    path.parent.mkdir(parents=True)
    logs.write(path, {"outcome": "truncated"})
    folder = tmp_path / "release"
    with pytest.raises(ValueError, match="Wrong release stage"):
        bundle.pack(root, "test", folder)
    bundle.pack(root, "development", folder)
    bundle.restore(folder, tmp_path / "copy", development=True)
    assert hashes(tmp_path / "copy") == hashes(root)
    bad = tmp_path / "wrong"
    bad.mkdir()
    identity["plan"]["episodes"] += 1
    logs.write(bad / "manifest.json", {"identity": identity})
    with pytest.raises(ValueError, match="transfer plan"):
        bundle.pack(bad, "development", tmp_path / "rejected")
