"""Supplementary checks use sealed controllers only."""

from copy import deepcopy

import pytest

from discovery import design as d
from discovery import lineage, readings, reference
from evaluator import sandbox
from tests.test_discovery_loop import fixture, report


def test_reference_is_identical_to_the_original_pickup():
    assert sandbox.identifier(reference.source()) == reference.PIN
    assert reference.paired([True, False, True, False], [False, False, True, True]) == {
        "reference_only": 1,
        "agent_only": 1,
        "both": 1,
        "neither": 1,
    }


def test_training_examples_prefer_an_actual_disagreement():
    family = fixture(d.Slot("peg", "prefix", 1), (4, 6, 6))
    assert readings.choose(family) == 4
    for v in family["versions"]:
        v["train"] = [{"result": "policy_error"}, *report(0, n=5)]
    assert readings.choose(family) == 1
    family["versions"][1]["train"][5]["result"] = "success"
    assert readings.choose(family) == 5
    with pytest.raises(ValueError):
        readings.verify(
            [(None, None, {"steps": 10})],
            [{"steps": 10, "calls": [[10, "landmarks", False]], "status": "matched"}],
        )


def test_reuse_demands_four_new_lines_and_a_substantial_match():
    code = "\n".join(f"    x{i} = np.asarray(some_variable[{i}])" for i in range(5))
    twin = "# claim\n\n" + code + "\n"
    match = lineage.literal(code, twin, [])
    assert match["lines"] == 5 and match["source_start"] == 1 and match["new_start"] == 3
    assert not lineage.literal(code, twin, [code])
    assert not lineage.literal(code, "\n".join(code.splitlines()[:3]), [])
    assert not lineage.literal("a\nb\nc\nd", "a\nb\nc\nd", [])


def test_select_variants_on_training_trials_without_peeking_at_validation():
    record = {
        "decisions": {
            stage: {k: {"rows": {}, "outcomes": {}} for k in d.TASKS} for stage in d.STAGES
        }
    }
    family = fixture(d.Slot("peg", "prefix", 1), (0, 1, 1))
    record["decisions"]["prefix"]["peg"]["rows"][family["name"]] = family
    panels = {v["name"]: report(n=16, wins=[6, 0, 16][i]) for i, v in enumerate(family["versions"])}
    record["decisions"]["validation"]["peg"]["outcomes"] = panels
    first = next(lineage.switches(record))
    assert first["chosen"] == 1 and first["losses"] == 6
    new = deepcopy(record)
    new["decisions"]["validation"]["peg"]["outcomes"][family["versions"][1]["name"]] = report(7, 16)
    changed = next(lineage.switches(new))
    assert changed["chosen"] == 1 and changed["gains"] == 1
