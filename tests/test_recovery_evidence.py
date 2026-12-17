"""Negative archive tests use a tiny synthetic rehearsal and no live generation."""

import io
import tarfile

import pytest

from evaluator import simulator as sim
from recovery import evidence
from recovery import protocol as p
from report import bundle
from search import logs


@pytest.fixture
def journal(tmp_path):
    root, archive = tmp_path / "source", tmp_path / "archive"
    root.mkdir()
    manifest = {"identity": {"id": "recovery-rehearsal"}}
    logs.write(root / "manifest.json", manifest)
    for stage in p.STAGES:
        (root / stage).mkdir()
        data = {"stage": stage}
        seal = {"pending": None, "summary": logs.digest(data)}
        logs.write(root / stage / "seal.json", seal)
        logs.write(
            root / p.receipt(stage).name,
            {
                "study": "recovery-rehearsal",
                "stage": stage,
                "data": data,
                "seal": seal,
                "previous": logs.digest(manifest),
            },
        )
    folder = root / "parents" / sim.PEG / "0001/parent"
    folder.mkdir(parents=True)
    (folder / "program.py").write_text("raise RuntimeError('Data only')\n")
    return root, archive


def test_minimal_round_trip_and_extra_record(journal, tmp_path):
    root, archive = journal
    for stage in p.STAGES:
        evidence.pack(stage, root=root, directory=archive, receipts=root)
    dest = tmp_path / "dest"
    saved = evidence.restore(dest, directory=archive, receipts=root)
    assert saved == evidence.verify(directory=archive, receipts=root, against=dest)
    assert saved["parents"]["files"] == 2
    with pytest.raises(FileExistsError):
        evidence.restore(dest, directory=archive, receipts=root)
    (dest / "test" / "timing.json").write_text("{}")
    with pytest.raises(ValueError, match="coverage"):
        evidence.verify(directory=archive, receipts=root, against=dest)
    path = archive / "test-001.tar.xz"
    path.write_bytes(path.read_bytes() + b".")
    with pytest.raises(ValueError, match="archive part"):
        evidence.restore(tmp_path / "new", directory=archive, receipts=root)
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize(
    "name",
    [
        "../manifest.json",
        "/test/seal.json",
        "test/../seal.json",
        "manifest.json",
        "test/.env",
        "test/seal.json\n",
        "test/sealXjson",
        "test/extra.py",
        f"test/{sim.PEG}/0100/usual/program.py",
        f"dispatch/test/{sim.PEG}/0001/parent/batch-031/response.json",
        f"test/{sim.PEG}/0001/fake/108.json",
    ],
)
def test_archive_rejects_unexpected_name(name):
    assert not evidence.allowed("test", name)


def test_refuse_private_or_linked_content(journal):
    root, archive = journal
    path = root / "parents" / sim.PEG / "0001/parent/program.py"
    path.write_bytes(b"DEEPSEEK_API_KEY=")
    with pytest.raises(ValueError, match="private"):
        evidence.pack("parents", root=root, directory=archive, receipts=root)
    assert not list(archive.iterdir())
    (root / "survey" / "timing.json").symlink_to(root / "survey" / "seal.json")
    with pytest.raises(ValueError, match="linked"):
        evidence.pack("survey", root=root, directory=archive, receipts=root)


def test_even_rehashed_invalid_member_cannot_escape(journal, tmp_path):
    root, archive = journal
    evidence.pack("survey", root=root, directory=archive, receipts=root)
    path = archive / "survey-001.tar.xz"
    with tarfile.open(path, "w:xz") as stream:
        member = tarfile.TarInfo("../outside")
        member.size = 1
        stream.addfile(member, io.BytesIO(b"x"))
    index = logs.read(archive / "survey.json")
    index["parts"][0].update(compressed=path.stat().st_size, sha256=bundle._digest(path))
    logs.write(archive / "survey.json", index)
    with pytest.raises(ValueError, match="archive member"):
        evidence.restore(tmp_path / "dest", directory=archive, receipts=root)
    assert not (tmp_path / "outside").exists()
    assert not (tmp_path / "dest").exists()
