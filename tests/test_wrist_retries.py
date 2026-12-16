"""The post hoc repair proposal disambiguates sources without changing collection."""

import copy
import json

import pytest

from wrist import retries


def test_bad_line_belongs_to_rejected_attempt_and_only_public_fields_are_used():
    anchor = "def step():\n    return move()\n"
    failed = "def step():\n\n    return check(a)\n"
    fault = {"line": 3, "exception": "UnboundLocalError", "private": "do not repeat"}
    assert retries.statement(anchor, 3) == ""
    message = retries.hint(failed, fault, 7, 3)
    assert "slot 7" in message and "slot 3" in message
    assert "private" not in message and "do not repeat" not in message
    assert "return check(a)" in message
    assert "return move()" not in message


def test_shortened_statement_cannot_insert_an_extra_prompt_paragraph():
    source = "    return " + repr("→" * 250) + "\n"
    text = retries.hint(source, {"line": 1, "exception": "ValueError"}, 4, 3)
    evidence = json.loads(text[text.index("{") :])
    assert len(evidence["code"]) == 180
    assert text.isascii() and len(text.splitlines()) == 1
    original = {
        "messages": [
            {"role": "system", "content": "unchanged"},
            {"role": "user", "content": "context\n\nedit grasp"},
        ],
        "model": "recorded",
    }
    snapshot = copy.deepcopy(original)
    modified = retries.prototype(original, text)
    assert original == snapshot
    assert modified["messages"][-1]["content"] == f"context\n\n{text}\n\nedit grasp"
    assert modified["model"] == original["model"]
    growth = len(json.dumps(modified).encode()) - len(json.dumps(original).encode())
    assert growth == len(json.dumps(text + "\n\n").encode()) - 2


@pytest.mark.parametrize("line", [-1, 0, True, 2, 15, "1"])
def test_missing_location_cannot_invent_a_hint(line):
    with pytest.raises(ValueError):
        retries.hint("source\n\n", {"line": line, "exception": "ValueError"}, 2, 2)


def test_unknown_exception_and_noncausal_source_are_rejected():
    with pytest.raises(ValueError, match="public fault"):
        retries.hint("x", {"line": 1, "exception": "inferred"}, 1, 1)
    with pytest.raises(ValueError, match="retry origin"):
        retries.hint("x", {"line": 1, "exception": "ValueError"}, 1, 2)


def test_cap_usage_preserves_shared_slot_charges():
    first = {"output": "100", "status": "invalid", "origin": "live", "operation": "initialize"}
    rows = [first, {**first, "origin": "shared"}, {**first, "output": "20"}]
    result = list(retries.completions(rows, 100))
    assert sum(r["tokens_at_cap"] for r in result if r["origin"] == "live") == 100
    assert sum(r["at_cap"] for r in result) == 2
    assert sum(r["output_tokens"] for r in result) == 220
    with pytest.raises(ValueError, match="cap classification"):
        list(retries.completions([{**first, "status": "evaluated"}], 100))
