"""The quartet archives must retain their own identity, decisions and exact files."""

import pytest

from quartet import protocol, release
from report import bundle
from search import logs
from study import workflow


def test_bundle_verifies_its_own_study_identity_and_survives_roundtrip(tmp_path, monkeypatch):
    manifest = {"id": protocol.ID, "plan": protocol.schedule(demo=True), "registration": "stub"}
    monkeypatch.setattr(protocol, "identity", lambda **kw: manifest)
    run = tmp_path / "study"
    dest = tmp_path / "out"
    run.mkdir()
    logs.write(run / "manifest.json", {"identity": manifest})
    logs.write(run / "selection.json", {"programs": {}})
    filename = run / "search" / "PegInsertionSide-v1/1116/wrist/slots/0001/request.json"
    filename.parent.mkdir(parents=True)
    logs.write(filename, {"slot": 1})
    for stage in workflow.STAGES:
        current = run / stage
        current.mkdir(exist_ok=True)
        for record in ("cursor", "seal"):
            logs.write(current / f"{record}.json", {"count": 1, "head": "a", "pending": None})
        bundle.pack(run, stage, dest)
    assert bundle.check(dest, against=run) == bundle.restore(dest, tmp_path / "copy")
    assert logs.read(tmp_path / "copy" / filename.relative_to(run)) == {"slot": 1}
    with pytest.raises(FileExistsError):
        bundle.restore(dest, tmp_path / "copy")
    logs.write(run / "manifest.json", {"identity": {**manifest, "registration": "forged"}})
    with pytest.raises(ValueError, match="Unexpected quartet"):
        bundle._identity(run)


@pytest.mark.parametrize(
    ("stage", "expected"), [("test", ""), ("validation", "10/"), ("search", "slots/0003/")]
)
def test_replay_paths(stage, expected):
    row = {"stage": stage, "job": "peg/42/wrist", "checkpoint": "10", "slot": "3", "scene": "100"}
    assert release.position(row) == f"{stage}/peg/42/wrist/{expected}100.json"
