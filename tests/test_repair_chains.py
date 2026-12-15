"""A failed search proposal can consume multiple opportunities to make a new edit."""

import pytest

from report import repair_chains as chains


def proposal(slot, status="evaluated", operation="initialize", parent="", wins=0):
    return {
        "job": "task/1/phase",
        "method": "phase",
        "slot": str(slot),
        "status": status,
        "operation": operation,
        "parent": str(parent),
        "origin": "shared" if slot == 4 else "live",
        "output_tokens": "150",
        "successes": str(wins),
    }


def test_traces_anchored_retries_and_winning_descendants():
    proposals = [
        proposal(1, "invalid"),
        proposal(2),
        proposal(3, "invalid"),
        proposal(4, "failed", "repair", 3),
        proposal(5, "evaluated", "repair", 4),
        proposal(6, "evaluated", "mutate", 5, wins=1),
        proposal(7, "duplicate", "mutate", 2),
        proposal(8, "evaluated", "repair", 7),
    ]
    attempts = chains.trace(proposals)
    assert [a["attempt"] for a in attempts] == [1, 2, 1]
    assert [a["trigger_slot"] for a in attempts] == [3, 3, 7]
    assert [a["on_winning_path"] for a in attempts] == [1, 1, 0]
    assert all(a["alternative_available"] and a["search_wins"] == 0 for a in attempts)
    a, b = chains.summarize(attempts)
    assert (a["slots"], a["jobs"], a["groups"]) == (2, 1, 1)
    assert a["live_output_tokens"] == b["live_output_tokens"] == 150
    assert a["failed"] == b["evaluated"] == 1
    proposals[4]["parent"] = "3"
    with pytest.raises(ValueError, match="repair parent"):
        chains.trace(proposals)


def test_fresh_sampling_and_interruption_do_not_trigger_repair():
    proposals = [
        proposal(1),
        proposal(2),
        proposal(3, "interrupted"),
        proposal(4, "failed", "mutate", 1),
    ]
    assert chains.trace(proposals) == []
    proposals[2]["status"] = "invalid"
    with pytest.raises(ValueError, match="schedule"):
        chains.trace(proposals)
    proposals[3] = proposal(4)
    for p in proposals:
        p["method"] = "fresh"
    assert chains.trace(proposals) == []


def test_repair_with_no_archive_cannot_switch_to_an_elite():
    proposals = [proposal(i, "invalid") for i in range(1, 4)]
    proposals.append(proposal(4, "evaluated", "repair", 3, wins=1))
    (attempt,) = chains.trace(proposals)
    assert not attempt["alternative_available"]
    assert attempt["on_winning_path"] and attempt["search_wins"] == 1
