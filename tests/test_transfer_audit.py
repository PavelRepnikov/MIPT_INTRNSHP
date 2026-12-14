"""Audit published transfer evidence without a GPU, a provider or a real candidate."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import fixed_panel
from evaluator import protocol, sandbox
from evaluator import simulator as sim
from report import evidence, transfer
from report import transfer_audit as audit
from report import transfer_replay as replay
from search import evaluation, logs


def _record(env, source, scene, **kwargs):
    # Synthetic results are used only in this test's private directory.
    reset = f"state-{scene}"
    layout = f"layout-{scene}"
    frame = bytes([scene]) * protocol.frame_size(False)
    physical = logs.digest([{}, layout, reset])
    data = physical.encode("ascii") + frame
    if env:
        env.path.mkdir(exist_ok=True)
        (env.path / f"{scene}.bin").write_bytes(hashlib.sha256(data).digest() + data)
    sensor = hashlib.sha256(frame).hexdigest()
    win = source == b"y" and scene == 30
    return {
        "simulator": {},
        "policy": sandbox.identifier(source),
        "success": win,
        "fault": {} if win else {"exception": "ValueError"},
        "capture": {"raw_sensor_sha256": sensor, "rounded_channels": 0},
        "monitor": {"events": {}, "closest_mm": None},
        "episode": {
            "seed": scene,
            "task": sim.PEG,
            "limit": 100,
            "state_hashes": [reset, "end"],
            "layout_hash": layout,
            "reset_sensor_hash": sensor,
            "actions": [[0] * 7],
            "elapsed_s": 0.1,
            "policy_s": 0.01,
            "outcome": "success" if win else "policy_error",
            "milestones": {"lifted": 1, "entered": 1} if win else {},
        },
    }


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    programs = {"10-1": b"x", "10-4": b"y", "11-1": b"z"}
    roles = [
        {"seed": 10, "founder": "10-1", "selected": "10-1", "final": "10-4"},
        {"seed": 11, "founder": "11-1", "selected": "11-1", "final": "11-1"},
    ]
    design = {
        "policies": {q: sandbox.identifier(p) for q, p in programs.items()},
        "roles": roles,
        "task": sim.PEG,
        "development_scenes": [20, 30],
        "model_calls": 0,
        "episode_cap": 6,
    }
    file = tmp_path / "frozen.json"
    file.write_text(json.dumps(design))
    monkeypatch.setattr(transfer, "DESIGN", file)
    monkeypatch.setattr(sim, "make_env", lambda *_: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(evaluation, "evaluate", _record)
    root = tmp_path / "journal"
    fixed_panel.run(
        root,
        design,
        programs,
        lambda c: transfer.contrasts(roles, c),
        implementation=transfer.__file__,
    )
    return root, design, programs


def test_transfer_archive_recomputes_counts_and_csv(fixture, tmp_path):
    root, design, programs = fixture
    summary, leaders, rows = audit.check(root, design)
    assert summary["counts"] == {"successes": 1, "episodes": 6, "actions": 6, "state_hashes": 12}
    assert summary["comparisons"]["final_minus_founder"]["difference_pp"] == 25
    assert len(leaders) == 6 and len(rows) == 6
    published = tmp_path / "published"
    published.mkdir()
    (root / "unrelated.txt").write_text("private")
    (root / "starts" / "100.bin").write_bytes(b"outside")
    audit._tables(published, summary, leaders, rows)
    archive = published / audit.JOURNAL
    evidence.write_archive(root, archive, audit._allowed(design))
    # The allowlist rejects the unrelated files even with valid-looking extensions.
    assert audit.verify(design, published) == summary
    receipt = replay.replay(None, programs, summary, rows)
    with audit.verified_journal(design, published) as (copy, actual, roles, trials):
        assert copy != root and copy.is_dir()
        assert (actual, roles, trials) == (summary, leaders, rows)
        assert replay.verify(actual, trials, receipt) == summary["counts"]
        forged = [{**trials[0], "trace_sha256": "wrong"}, *trials[1:]]
        with pytest.raises(ValueError, match="differs"):
            replay.verify(actual, forged, receipt)
    assert not copy.exists()
    with (published / "leaders.csv").open("a") as out:
        out.write("changed")
    with pytest.raises(ValueError, match="leaders.csv"):
        audit.verify(design, published)


def test_history_resolves_relative_archive_from_the_callers_directory(tmp_path, monkeypatch):
    source = tmp_path / "results"
    source.mkdir()
    monkeypatch.chdir(source)
    monkeypatch.setattr(audit.provenance, "PROJECT", tmp_path)
    queries = []

    def no_history(*args):
        queries.append(args[-1])
        return b""

    monkeypatch.setattr(audit.provenance, "_git", no_history)
    for path in (Path(audit.JOURNAL), source / audit.JOURNAL):
        with pytest.raises(ValueError, match="No publication commit"):
            audit._history(path)
    assert queries == [Path("results") / audit.JOURNAL] * 2


def test_transfer_replay_reuses_complete_checks_only(fixture, tmp_path, monkeypatch):
    root, design, programs = fixture
    summary, _, rows = audit.check(root, design)
    work = tmp_path / "checkpoints"
    first = replay.replay(None, programs, summary, rows, work=work)
    assert replay.verify(summary, rows, first) == summary["counts"]
    monkeypatch.setattr(evaluation, "evaluate", lambda *_: pytest.fail("Unexpected replay"))
    assert replay.replay(None, programs, summary, rows, work=work) == first
    with pytest.raises(ValueError, match="differs"):
        replay.verify(summary, rows, {**first, "checks": first["checks"][:-1]})
    altered = [{**rows[0], "trace_sha256": "different"}, *rows[1:]]
    with pytest.raises(ValueError, match="checkpoint"):
        replay.replay(None, programs, summary, altered, work=work)
    monkeypatch.setattr(evaluation, "evaluate", _record)
    with pytest.raises(ValueError, match="Different execution"):
        replay.replay(None, programs, summary, altered)


def test_frames_and_incomplete_attempts_are_checked(fixture):
    root, design, _ = fixture
    path = root / "starts" / "30.bin"
    assert audit._frame(path)
    path.write_bytes(path.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Corrupt"):
        audit._frame(path)
    with pytest.raises(ValueError, match="evidence"):
        audit.check(root, design)
    record = _record(None, b"x", 30)
    assert not audit._allowed(design)(Path("10-1/31.json"))
    with pytest.raises(ValueError, match="reset"):
        audit._episode(record, ("another", "different"))
    logs.write(root / "10-1" / "missing.json", {"scenes": [20]})
    with pytest.raises(ValueError, match="replaced"):
        audit._rows(root, design, "10-1", {}, {}, {})
