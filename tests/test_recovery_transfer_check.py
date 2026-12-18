import random

import pytest

from recovery.transfer import check, export
from recovery.transfer import design as d


def test_new_wins_cannot_replace_lost_wins_and_fallback_is_no_evidence():
    before = ["success", "policy_error", "truncated", "invalid_action", "policy_timeout"]
    after = ["truncated", "success", "policy_timeout", "truncated", "success"]
    result = check.compare(before, after, True)
    assert (result["kept"], result["gained"], result["lost"]) == (0, 2, 1)
    assert (
        result["cleared"],
        result["new_faults"],
        result["fault_to_win"],
        result["fault_to_miss"],
    ) == (3, 1, 2, 1)
    assert result["preserved_reduction"] == result["preserved_resolution"] == 0
    assert check.compare(before, before, False)["preserved_reduction"] == 0
    assert (
        check.compare(["truncated", "policy_error"], ["success", "success"], True)[
            "preserved_reduction"
        ]
        == 0
    )


def test_distinguish_partial_complete_and_unknown_preservation():
    before = ["success", "invalid_action", "policy_error", "truncated"]
    after = ["success", "truncated", "policy_error", "truncated"]
    partial = check.compare(before, after, True)
    assert partial["preserved_reduction"] == 1 and partial["preserved_resolution"] == 0
    after[2] = "interrupted"
    missing = check.compare(before, after, True)
    assert missing["incomplete_pairs"] == 1 and missing["preserved_reduction"] == 0
    after[2] = "success"
    complete = check.compare(before, after, True)
    assert complete["preserved_reduction"] == complete["preserved_resolution"] == 1
    assert complete["fault_to_win"] == complete["fault_to_miss"] == 1


def test_independent_gate_matches_collection_for_complete_and_short_records():
    rng = random.Random(137)
    for _ in range(500):
        before = rng.choices(sorted(check.KNOWN), k=20)
        after = rng.choices(sorted(check.KNOWN | check.GAPS), k=rng.choice([19, 20]))
        assert d.gate(before, after) == check.accept(before, after)
        after = rng.choices(sorted(check.KNOWN), k=20)
        assert d.gate(before, after) == check.accept(before, after)


def test_matching_uses_every_byte_outside_span_including_driver():
    before = ([b"leave\n", b"old\n", b"tail\n"], {"phase": {"start": 2, "end": 2, "hash": "a"}})
    after = ([b"new\n", b"extra\n", b"never\n"], {"phase": {"start": 1, "end": 2, "hash": "b"}})
    assert check.assemble(before, after, "phase", b"driver") == check.policy(
        b"leave\nnew\nextra\ntail\ndriver"
    )
    assert check.assemble(before, before, "phase", b"driver") is None


def test_interrupted_screen_tail_cannot_be_filled_from_a_later_attempt(tmp_path):
    path = tmp_path / "screen.csv.xz"
    observations = [
        {
            "slot": 1,
            "name": "policy001",
            "policy": "a",
            "index": j + 1,
            "scene": j,
            "outcome": value,
            "steps": None,
            "layout": None,
            "reset": None,
            "record": None,
        }
        for j, value in enumerate(["interrupted", "truncated"])
    ]
    export.table(path, observations)
    fake = {
        "panels": [[0, 1]],
        "jobs": [{"slot": 1, "name": "policy001", "policy": "a", "reason": ""}],
    }
    with pytest.raises(ValueError, match="unattempted screen tail"):
        check.episodes(tmp_path, "screen", fake)
