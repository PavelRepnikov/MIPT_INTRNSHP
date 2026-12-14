"""Check the self-contained discovery archives with no model or simulator."""

import io
import tarfile
from pathlib import Path

import pytest

from benchmarks import deepseek
from evaluator import simulator as sim
from report import discovery, evidence

PUBLISHED = Path("experiments/results/discovery")


def test_original_peg_search_keeps_votes_separate_from_mutation_opportunities():
    result = discovery.read(PUBLISHED / "peg-entry.tar.xz")
    rows = result["rows"]
    assert [row["fresh"] for row in rows] == [6, 5, 6]
    assert [row["eligible"] for row in rows] == [0, 0, 0]
    assert all(row["first_parent"] is None and row["first_flag"] is None for row in rows)
    assert sum(row["called_place"] for row in rows) == 112
    assert sum(row["place_failure"] for row in rows) == 12
    assert sum(row["votes"] for row in rows) == 6
    assert result["decisions"]["flag_rate"] is None
    assert result["decisions"]["proposals_per_eligible_parent"] is None
    assert sum(row["invalid_restricted"] for row in rows) == 8


def test_complete_d2_record_is_reproducible(tmp_path, monkeypatch):
    def offline(*_):
        pytest.fail("Archive audits require neither a model nor a simulator")

    monkeypatch.setattr(deepseek, "token", offline)
    monkeypatch.setattr(sim, "make_env", offline)
    root = tmp_path / "study"
    archive = PUBLISHED / "assembly-probe.tar.xz"
    summary = evidence.unpack(archive, root)
    assert summary["verified"]["actions"] == 8000
    assert summary["verified"]["successes"] == 0
    assert summary["usage"]["invalid"] == 1
    assert summary["usage"]["charged_search"] == 6 and summary["usage"]["search_calls"] == 4
    (root / ".env").write_text("private")
    copy = tmp_path / "copy.tar.xz"
    assert evidence.pack(root, copy) == summary
    assert copy.read_bytes() == archive.read_bytes()
    with pytest.raises(FileExistsError):
        evidence.unpack(copy, root)
    (root / "inputs.json").write_text("{}")
    with pytest.raises(ValueError, match="records changed"):
        evidence.check(root)


@pytest.mark.parametrize(
    "name", ["../outside", "panels/../../outside.json", "/tmp/file.json", ".env"]
)
def test_unpack_rejects_nonjournal_files(tmp_path, name):
    payload = tmp_path / "bad.tar.xz"
    with tarfile.open(payload, "w:xz") as tar:
        item = tarfile.TarInfo(name)
        item.size = 3
        tar.addfile(item, io.BytesIO(b"bad"))
    with pytest.raises(ValueError, match="Unexpected file"):
        evidence.unpack(payload, tmp_path / "result")
    assert not (tmp_path / "outside.json").exists()
