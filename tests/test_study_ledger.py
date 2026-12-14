"""Interruption and corruption tests. No provider, GPU or official evaluation."""

import pytest

from search import logs
from study.ledger import Journal


def test_recover_an_uncertain_attempt_without_paying_twice(tmp_path):
    base = tmp_path / "phase"
    file = base / "slot" / "response.json"
    reservations = []

    def lost():
        reservations.append(1)
        raise RuntimeError("no response")

    journal = Journal(base, "start")
    with pytest.raises(RuntimeError, match="no response"):
        journal.attempt(file, "Q", lost, lost={"generation": None})
    with pytest.raises(ValueError, match="different inputs"):
        Journal(base, "start").attempt(file, "other", lost, lost={})
    assert not file.exists()
    for _ in range(2):
        resumed = Journal(base, "start")
        result = resumed.attempt(file, "Q", lost, lost={"generation": None})
        assert result == {"generation": None}
        resumed.finish(result)
    assert reservations == [1]
    with pytest.raises(ValueError, match="Incomplete"):
        Journal(base, "start").finish(result)


def test_durable_response_wins_even_with_an_unfinished_cursor(tmp_path):
    base = tmp_path / "test"
    file = base / "12.json"
    original = {"state": "recorded"}

    def killed():
        logs.write(file, original)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        Journal(base, "prior").attempt(file, "12", killed, lost={})
    reopened = Journal(base, "prior")
    assert reopened.attempt(file, "12", lambda: pytest.fail("double scoring"), lost={}) == original
    reopened.finish(original)
    digest = file.read_bytes()
    sealed = Journal(base, "prior")
    assert sealed.attempt(file, "12", killed, lost={}) == original
    with pytest.raises(ValueError, match="sealed"):
        sealed.attempt(base / "13.json", "13", killed, lost={})
    assert file.read_bytes() == digest


def test_changed_prefix_cannot_be_extended_or_closed(tmp_path):
    base = tmp_path / "search"
    one, two = base / "1.json", base / "2.json"
    journal = Journal(base, "prior")
    journal.attempt(one, "A", lambda: {"a": 1}, lost={})
    logs.write(one, {"a": 2})
    resumed = Journal(base, "prior")
    resumed.attempt(one, "A", lambda: pytest.fail("rebill"), lost={})
    with pytest.raises(ValueError, match="history"):
        resumed.attempt(two, "B", lambda: pytest.fail("new call"), lost={})
    with pytest.raises(ValueError, match="changed stage"):
        resumed.finish({})
    one.unlink()
    with pytest.raises(ValueError, match="Missing completed"):
        Journal(base, "prior").attempt(one, "A", lambda: pytest.fail("rebill"), lost={})


def test_seal_binds_deterministic_artifacts_and_previous_stage(tmp_path):
    base = tmp_path / "test"
    key = base / "source.py"
    journal = Journal(base, "initial")
    journal.program(key, b"tested")
    journal.fixed(base / "row.json", {"trial": 1})
    journal.finish({"wins": 1})
    for previous, summary in [("changed", {"wins": 1}), ("initial", {"wins": 2})]:
        replay = Journal(base, previous)
        replay.program(key, b"tested")
        replay.fixed(base / "row.json", {"trial": 1})
        with pytest.raises(ValueError):
            replay.finish(summary)
    key.write_bytes(b"edited")
    with pytest.raises(ValueError, match="Saved program"):
        Journal(base, "initial").program(key, b"tested")
