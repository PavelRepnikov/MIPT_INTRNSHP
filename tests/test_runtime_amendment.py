"""A timing exception may affect a decision, but it never earns a retry or edits a row."""

import inspect
from copy import deepcopy
from types import SimpleNamespace

import pytest

from collection import amendment
from search import logs
from study import searches


def ep(n, *, error="CandidateExited", outcome="policy_error", seconds=10.05):
    return {
        "policy": "candidate:a",
        "simulator": {},
        "policy_timeout_s": 5.0,
        "success": outcome == "success",
        "capture": {},
        "driver": [0] * n,
        "episode": {
            "task": "kit",
            "seed": 23,
            "limit": 200,
            "layout_hash": "a",
            "reset_sensor_hash": "frame",
            "actions": list(range(n)),
            "state_hashes": list(range(n + 1)),
            "outcome": outcome,
            "error_type": error,
            "policy_s": seconds,
            "elapsed_s": 12,
        },
    }


def test_only_change_to_registered_search():
    old, new = (inspect.getsource(module._search) for module in (searches, amendment))
    assert new == old.replace(
        'raise ValueError("Identical proposals yielded different decisions")',
        "check_peer(journal.path, job, slot, peer, decision)",
    )
    for name in set(amendment._search.__code__.co_names) & set(vars(searches)):
        assert getattr(amendment, name) is getattr(searches, name)
    with (
        pytest.raises(RuntimeError, match="already active"),
        amendment.applied(),
        amendment.applied(),
    ):
        pass
    assert inspect.getsource(searches._search) == old


def test_read_only_and_keep_all_outcomes():
    a = ep(153)
    b = ep(168)
    assert amendment.compare(a, ep(153, seconds=10.69)) is None
    original = deepcopy((a, b))
    event = amendment.compare(a, b)
    assert event["common_actions"] == 153 and not event["native_changed"]
    assert amendment.compare(b, a)["lengths"] == [168, 153]
    assert (a, b) == original
    complete = ep(154, outcome="success", error=None)
    assert amendment.compare(a, complete)["native_changed"]
    assert (
        amendment.compare(ep(20, outcome="policy_timeout", error=None), b)["common_actions"] == 20
    )


@pytest.mark.parametrize(
    "key",
    [
        "state_hashes",
        "actions",
        "driver",
        "layout_hash",
        "reset_sensor_hash",
        "seed",
        "policy",
        "policy_timeout_s",
        "simulator",
    ],
)
def test_timing_never_excuses_a_different_common_prefix(key):
    a = ep(153)
    b = ep(168)
    target = b if key in b else b["episode"]
    if isinstance(target[key], list):
        target[key][-18] = 2000
    else:
        target[key] = "different"
    with pytest.raises(ValueError, match="Unexplained"):
        amendment.compare(a, b)


@pytest.mark.parametrize(
    "early",
    [
        ep(51, seconds=0.1),
        ep(51, error="CandidateException"),
        ep(51, error=None, outcome="success"),
        ep(51, error=None, outcome="invalid_action"),
        ep(51, error=None, outcome="truncated"),
    ],
)
def test_unexplained_early_stops_never_pass(early):
    with pytest.raises(ValueError, match="Unexplained"):
        amendment.compare(early, ep(52))


def test_identical_length_with_different_labels_fails():
    a = ep(50)
    b = deepcopy(a)
    b["diagnosis"] = {"first": "grasp"}
    with pytest.raises(ValueError, match="Unexplained"):
        amendment.compare(a, b)


def test_log_pairs_and_close_history_scope(tmp_path):
    a, b = "kit/2/fresh", "kit/2/phase"
    for key, n in ((a, 153), (b, 168)):
        folder = logs.folder(tmp_path / key, 2)
        folder.mkdir(parents=True)
        logs.write(folder / "23.json", ep(n))
    peer = {"key": a, "decision": {"policy": "candidate:a", "behavior": "x"}}
    actual = {"policy": "candidate:a", "behavior": "y"}
    job = SimpleNamespace(key=b, scenes=[23])
    with amendment.applied() as events:
        amendment.check_peer(tmp_path, job, 2, peer, actual)
        assert events[0]["earlier"] == a and events[0]["later"] == b
        assert events[0]["scene"] == 23 and events[0]["slot"] == 2
        with pytest.raises(ValueError, match="edits"):
            amendment.check_peer(tmp_path, job, 2, peer, {**actual, "edit": {}})
    assert searches._search is not amendment._search
    assert logs.digest(actual) != logs.digest(peer["decision"])
