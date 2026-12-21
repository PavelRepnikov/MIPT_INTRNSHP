"""Round-trip the registered experiment on empty replies. No credentials or simulators."""

import shutil

import pytest

from benchmarks import deepseek
from lessons import evidence, journal, plan, study, tokens
from search import logs, model


def test_reject_unknown_files_and_escape_paths():
    fixed = evidence.required("fork", plan.design())
    for name in (
        ".env",
        "/tmp/x",
        "search/repeat-01/../arbitrary",
        "search/repeat-01/returns/peg-prefix-01.0.py",
        "memory/repeat-01/requests/review/.env",
        "search/repeat-04/requests/test/request.json",
        "search/repeat-01/validation/peg/episodes/10/" + "a" * 64 + ".json",
    ):
        assert not evidence.allowed(name, "fork", fixed)
    assert evidence.allowed("search/repeat-01/returns/assembly-report-04.1.json", "fork", fixed)
    assert evidence.allowed(
        "search/repeat-02/prefix/peg/episodes/12/" + "e" * 64 + ".json", "fork", fixed
    )
    with pytest.raises(ValueError):
        evidence.required("fork", {"ledger": ["../outside"]})


@pytest.fixture
def empty(tmp_path, monkeypatch):
    root = tmp_path / "raw"
    receipts = tmp_path / "receipts"
    receipts.mkdir()
    lock = {"design": plan.design()}
    registration = tmp_path / "registration.json"
    logs.write(registration, lock)
    monkeypatch.setattr(plan, "LOCK", registration)
    monkeypatch.setattr(journal, "RECEIPTS", receipts)
    monkeypatch.setattr(plan, "ROOT", root)
    monkeypatch.setattr(plan, "verify", lambda **kw: lock)
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
    monkeypatch.setattr(deepseek, "token", lambda: "fixture")
    monkeypatch.setattr(model, "propose", lambda body: None)
    result = study.execute(root, workers=1, limit=60)
    assert result["usage"]["replies"] == 0 and result["usage"]["reservations"] == 60
    assert result["paired"]["mean"]["tied"] == 3
    for phase in plan.PHASES:
        path = root if phase == "memory" else root / "search"
        shutil.copyfile(path / f"{phase}.json", receipts / f"{phase}.json")
    return root


def test_pack_verify_and_restore_without_running_real_code(tmp_path, empty):
    directory = tmp_path / "evidence"
    for phase in evidence.PHASES:
        result = evidence.pack(phase, empty, directory)
        assert result["parts"] == 1 and result["files"] > 1
    dest = tmp_path / "restored"
    evidence.restore(dest, directory=directory)
    assert study.execute(dest) == study.execute(empty)
    with pytest.raises(FileExistsError):
        evidence.restore(dest, directory=directory)
    with (directory / "fork-001.tar.xz").open("ab") as file:
        file.write(b"extra")
    with pytest.raises(ValueError):
        evidence.verify("fork", directory)
