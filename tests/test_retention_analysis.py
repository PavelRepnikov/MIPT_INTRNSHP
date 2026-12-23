"""Matched estimates, mechanical provenance and a synthetic release through both readers."""

import hashlib

import pytest

from discovery import collect
from retention import analysis, ancestry, archive, check, evidence, export, plan, replay, study
from search import logs
from tests.test_retention import fake


def test_preconditions_and_directed_transitions():
    a = [{"seed": k, "index": k, "H": int(k % 2)} for k in range(4)]
    b = [{"seed": k, "index": k, "H": int(k >= 2)} for k in range(4)]
    counts = analysis.compare(a, b, "H", 4)
    assert counts["both"] == counts["gains"] == counts["losses"] == counts["neither"] == 1
    assert analysis.aggregate([counts])["kept_pct"] == 50
    assert analysis.compare(a, [], "H", 4)["delta_pp"] == -50
    assert analysis.compare([], b, "H", 4)["delta_pp"] == 50
    with pytest.raises(ValueError, match="same scenes"):
        analysis.compare(a, b[::-1], "H", 4)


def test_disjoint_code_evidence_and_prefixes():
    text = "def f(x):\n return x*x + x*x + x*x + x*x"
    n, hits = ancestry.attribution("# hi\n" + text, {"A": text, "X": "def g():\n return 0"})
    assert n == hits["A"] and hits["X"] == 0
    assert ancestry.attribution(text, {"A": text, "X": text})[1] == {"A": 0, "X": 0}
    assert ancestry.prefix([[0], [0]], [[1e-5], [1e-4]]) == 1
    assert ancestry.prefix([], [[1]]) == 0 and ancestry.prefix(None, []) is None
    assert ancestry.vote(1, 2) == "other" and ancestry.vote(None, 0) == "missing"


def test_invalid_placement_order():
    trial = {
        "task": "assembly",
        "step_piece_1_lifted": 1,
        "step_first_piece_assembled": 2,
        "step_piece_2_lifted": 4,
        "step_lost_insert": 4,
    }
    assert analysis.events(trial.copy())["ordered"] == 0
    assert analysis.events(trial.copy())["placement_lost"] == 1
    assert analysis.events(dict(trial, step_lost_insert=None))["placement_kept"] == 1
    absent = analysis.events(dict(trial, step_first_piece_assembled=None, step_lost_insert=None))
    assert absent["placement_kept"] == absent["placement_lost"] == 0
    assert "placement_kept" not in analysis.metrics("peg")
    assert analysis.events(dict(trial, step_lost_insert=8))["ordered"] == 1
    assert analysis.events(dict(trial, step_piece_2_lifted=1))["ordered"] == 0


def test_simulated_release(tmp_path, monkeypatch):
    root, calls = fake(tmp_path, monkeypatch)
    lock = tmp_path / "registration.json"
    logs.write(lock, plan.verify())
    monkeypatch.setattr(plan, "LOCK", lock)
    base = collect.Book._submit
    seen = set()

    def physical(book, missing):
        if not book.pool:
            return
        base(book, missing)
        for key in missing:
            p = collect.path_for(book.folder, *key)
            if p in seen:
                continue
            seen.add(p)
            policy, seed = key
            packet = logs.read(p)
            data = packet["result"]
            data.update(policy=policy, success=data["episode"]["outcome"] == "success")
            digest = logs.digest([{}, str(seed), "start"])
            start = book.frames / "starts" / f"{seed}.bin"
            start.parent.mkdir(parents=True, exist_ok=True)
            blob = digest.encode() + b"dummy"
            start.write_bytes(hashlib.sha256(blob).digest() + blob)
            data["episode"].update(
                reset_sensor_hash=check.sha(b"dummy"), state_hashes=["start", "one"]
            )
            logs.write(p, packet)

    monkeypatch.setattr(collect.Book, "_submit", physical)
    with pytest.raises(RuntimeError, match="without resending"):
        study.execute(root, live=True, through="fork", limit=60)
    for phase in plan.PHASES:
        study.execute(root, live=True, through=phase, limit=60 if phase == "fork" else None)
        study.seal(phase)
    assert len(calls) == 60
    out = tmp_path / "results"
    logs.write(tmp_path / "archive.json", logs.read(archive.FILE))
    journal, results = export.tables(root)
    for name, value in {"journal": journal, **results, "descent": ancestry.generate(root)}.items():
        export.write(out, name, value, True)
    result = analysis.derive(out)
    assert result["summary"]["primary"]["n"] == 1280
    assert result["summary"]["primary"]["recent"] + result["summary"]["primary"]["hold"] == 1
    assert len(result["learning"]) == 80 and len(result["immediate"]) > 120
    assert len(replay.jobs_from(check.table(out / "trials.csv"))) == result["summary"]["distinct"]
    compressed = tmp_path / "evidence"
    for phase in plan.PHASES:
        evidence.pack(phase, root, compressed)
    assert check.raw(tmp_path)["starts"] == 1500
    fresh = tmp_path / "restore"
    evidence.restore(fresh, directory=compressed)
    assert study.execute(fresh) == study.execute(root)
    row = next(compressed.glob("test-*.tar.xz"))
    row.write_bytes(row.read_bytes()[:-2])
    with pytest.raises(ValueError, match="compressed part"):
        check.raw(tmp_path)
