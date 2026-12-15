"""An exact digest must be reproducible. Different replays must retain the new trace."""

from collections import Counter
from copy import deepcopy

import pytest

from report import replica
from tests.test_runtime_amendment import ep


def record(n, **kwargs):
    r = ep(n, **kwargs)
    r["capture"]["rounded_channels"] = 0
    return r


KEY = ("test", "kit", "candidate:a", 23)


def test_matching_input_compacts_away_time_but_keeps_digest():
    first, again = record(4), record(4, seconds=13)
    again["capture"]["rounded_channels"] = 2
    data = replica.compact(KEY, first, again)
    assert data["trial"] is None and data["rounded_channels"] == 2
    assert replica.expand(KEY, data, first) == first
    with pytest.raises(ValueError, match="Fingerprint"):
        replica.expand(KEY, data, record(3))
    with pytest.raises(ValueError, match="misordered"):
        replica.expand(KEY, {**data, "input": list(KEY[::-1])}, first)
    with pytest.raises(ValueError, match="Incompatible"):
        replica.compact(KEY, first, {**first, "policy": "another"})


def test_a_different_replay_preserves_all_original_states():
    first, again = record(4), record(8, error=None, outcome="success")
    saved = replica.compact(KEY, first, again)
    assert replica.expand(KEY, saved, first) == again
    changed = deepcopy(saved)
    changed["trial"]["episode"]["state_hashes"][0] = 705
    with pytest.raises(ValueError, match="Fingerprint"):
        replica.expand(KEY, changed, first)
    with pytest.raises(ValueError, match="Incompatible"):
        replica.compact(("search", *KEY[1:]), first, first)


def test_compare_every_record_even_after_finding_a_match(tmp_path, monkeypatch):
    first = record(4)
    other = record(6, error=None, outcome="success")
    unexplained = deepcopy(other)
    unexplained["episode"]["actions"][2] = 99
    paths = []
    for i, r in enumerate([first, other, unexplained]):
        paths.append(tmp_path / f"{i}.json")
        replica.logs.write(paths[-1], r)
    monkeypatch.setattr(replica, "source_path", lambda *_: None)
    monkeypatch.setattr(replica.sandbox, "load_source", lambda *_: b"")
    monkeypatch.setattr(replica.sandbox, "identifier", lambda *_: KEY[2])
    totals, changes = Counter(), []
    replica.assess(tmp_path, KEY, paths, replica.compact(KEY, first, other), totals, changes)
    assert totals["inputs"] == 1 and totals["records"] == 3
    assert totals["exact"] == totals["runtime"] == totals["unexplained"] == 1
    assert totals["native_changed"] == 1 and totals["native"] == 2
    assert [r["record"] for r in changes] == ["0.json", "2.json"]
