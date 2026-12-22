"""Hypothetical prompts must be branch-local and leave the actual requests unchanged."""

from copy import deepcopy

import pytest

from discovery import lab
from lessons import check, generate, plan, preview
from search import logs


def slot(name):
    return next(s for _, s in lab.schedule(plan.SPEC) if s.name == name)


def test_one_local_previous_proposal_and_immutable_body():
    actual = {
        "shown": ["peg-lesson-04", "peg-prefix-01"],
        "body": {
            "messages": [
                {"role": "system", "content": "fixed"},
                {"role": "user", "content": "local\n\n" + generate.FORMAT},
            ]
        },
    }
    original = deepcopy(actual)
    packet = {"admitted": False, "reserved_names": []}
    propose = slot("peg-lesson-05")
    lookup = {"peg-lesson-04": packet}.__getitem__
    previous, seen, body = preview.supplement(propose, actual, lookup)
    assert previous == "peg-lesson-04" and seen == packet
    assert actual == original
    assert body["messages"][0] == actual["body"]["messages"][0]
    user = body["messages"][1]["content"]
    assert user.startswith("local\n\nPrevious local proposal, turn 4.")
    assert user.endswith(generate.FORMAT)
    assert "lesson" not in user
    for wrong in ("peg-report-04", "peg-lesson-05", "assembly-lesson-04"):
        actual["shown"] = [wrong]
        with pytest.raises(ValueError, match="visible"):
            preview.supplement(propose, actual, lookup)
    for name in ("peg-prefix-01", "peg-prefix-02"):
        assert preview.supplement(slot(name), {"shown": []}, lookup) is None


def test_public_preview_matches_registered_histories_and_budget():
    rows = check.table(preview.OUT)
    assert len(rows) == len({(x["repeat"], x["request"]) for x in rows}) == 42
    files = logs.read(plan.HERE / "results/journal.json")["files"]
    for row in rows:
        path = f"search/repeat-{int(row['repeat']):02}/requests/{row['request']}/request.json"
        request = files[path]
        assert request["shown"][0] == row["previous"] == slot(row["request"]).history()[-1]
        assert int(row["original_tokens"]) == request["input_estimate"]
        assert int(row["preview_tokens"]) == int(row["extra_tokens"]) + request["input_estimate"]
        assert row["fits"] == "True"
    assert max(int(x["preview_tokens"]) for x in rows) == 19836
    assert max(int(x["preview_bytes"]) for x in rows) == 57812
    assert sum(int(x["extra_tokens"]) for x in rows) == 11259
    reserved = [r for r in rows if r["reserved"]]
    idle = [r for r in rows if int(r["zero_arm_trials"] or 0)]
    assert len(reserved) == 9 and len(idle) == 6
    assert all(r["zero_arm_trials"] == "18" for r in idle)
    assert {r["task"] for r in reserved + idle} == {"assembly"}
    assert len({(r["repeat"], r["previous"]) for r in reserved + idle}) == 12
