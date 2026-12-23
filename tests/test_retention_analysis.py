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
    assert len(result["winner_prompts"]) == 10
    for name in ("immediate", "pairs"):
        export.write(out, name, result[name], True)
        label = "hold" if name == "immediate" else "after"
        for actual, expected in zip(analysis.table(out, name), result[name], strict=True):
            assert actual[label] == expected[label]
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


def test_development_comparisons_follow_the_recommendation():
    def row(version, lift, goal, signal, **fields):
        return {
            "stage": "fork",
            "unit": "u",
            "version": version,
            "v": int(version[-1]),
            "turn": 2,
            "arm": "hold" if version[0] == "F" else "anchor",
            "index": 1,
            "seed": 981,
            "task": "peg",
            "lift": lift,
            "next": goal,
            "H": signal,
            "fault": 0,
            "outcome": "truncated",
            **fields,
        }

    rows = [
        row("A.2", 1, 1, 1),
        row("F.0", 1, 0, 1),
        row("F.1", 0, 0, 0),
        row("F.2", 1, 1, 1, fault=1),
        row("F.0", 0, 0, 0, stage="test"),
    ]
    calls = [{"unit": "u", "name": "F", "recommended": "A.2"}]
    results = analysis.directions(rows, calls)
    assert len(results) == 8
    for d in results:
        assert d["pairs"] == 3 and d["valid"] == 2 - (d["source"] == "variants")
        assert d["lift_H_correct"] == 1
        assert d["next_H_both"] == d["next_losses"] == int(d["source"] == "recommended")
        assert not d["next_gains"]
    rows[3]["outcome"] = "interrupted"
    assert all(r["source"] == "recommended" for r in analysis.directions(rows, calls))
    rows[1]["seed"] += 1
    with pytest.raises(ValueError, match="common start"):
        analysis.directions(rows, calls)


def test_one_pair_can_have_the_wrong_sign():
    a = {"lift": 1, "next": 0, "H": 1, "fault": 0}
    b = dict(a, next=1, H=0, unit="unit", version="E.2")
    result = analysis.direction("recommended", "fork", "all", "peg", [(a, b)])
    assert result["next_H_reversed"] == result["next_gains"] == 1
    assert result["next_H_correct"] == result["next_losses"] == 0


def test_missing_recording_is_not_a_measured_true_negative():
    row = {
        "stage": "validation",
        "task": "assembly",
        "distinct": 1,
        "arm": "hold",
        "fault": 1,
        "outcome": "interrupted",
        "H": 0,
        "lift": 0,
        "own": None,
    }
    t = list(analysis.motions([row, {**row, "outcome": "policy_error"}]))
    group = {
        r["include"]: r
        for r in t
        if r["stage"] == "validation" and r["task"] == "assembly" and r["pool"] == "new"
    }
    assert group["recorded"]["interrupted"] == 1
    assert group["recorded"]["true_negative"] == group["recorded"]["n"] == 1
    assert group["without_fault"]["n"] == 0
