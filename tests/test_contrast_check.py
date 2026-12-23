"""Independent data reconstruction and corruption checks, without a model client."""

import random
from copy import deepcopy

import pytest

from contrast import check, credit, messages, signals, study
from lessons import tokens
from tests.test_contrast import fill, material


def test_standard_library_checker_agrees_with_trace_projection():
    rng = random.Random(27723)
    for i in range(500):
        events = [
            [t, rng.choice([255, 2]), rng.choice([-1, 0, 1]), rng.choice([-1, 0, 1])]
            for t in range(rng.randrange(27))
        ]
        if events and i % 7 == 0:
            events[-1][-1] = 2
        notes = {"status": "matched", "events": events}
        if i % 20 == 0:
            notes = {"status": "unavailable", "events": []}
        assert check.indicators(notes) == signals.read({"notes": notes})


def test_first_message_independent_reconstruction_and_negative_controls(monkeypatch):
    cases, units = material()
    monkeypatch.setattr(tokens, "size", lambda text: len(text.encode()) // 6)
    u = next(iter(units.values()))
    first = u["pairs"][0]
    donor = cases[u["donor"]]
    rows = {k: fill(r) for k, r in credit.anchors(cases, u).items()}
    req = messages.pair(u, first, rows, donor)[first["names"]["paired"]]
    assert check.message(req, rows, donor) == "B.0"
    tampered = deepcopy(req)
    tampered["sample"]["standard"]["hash"] = "missing"
    with pytest.raises(ValueError, match="sample hash"):
        check.message(tampered, rows, donor)
    tampered = deepcopy(req)
    tampered["aliases"]["G"] = "C"
    with pytest.raises(ValueError, match="own earlier turns"):
        check.message(tampered, rows, donor)
    tampered = deepcopy(req)
    tampered["sample"]["paired"]["tokens"] = 24001
    with pytest.raises(ValueError, match="budgets"):
        check.message(tampered, rows, donor)
    tampered = deepcopy(req)
    tampered["body"]["messages"][1]["content"] += " ."
    with pytest.raises(ValueError, match="delimiters"):
        check.message(tampered, rows, donor)


def test_absent_and_faulted_choices_are_not_dropped():
    def trials(n, final):
        return [{"result": "truncated"}] * (n - 1) + [{"result": final}]

    label = "C.0"
    train = trials(6, "policy_error")
    rows = {
        "C": {"arm": "paired", "turn": 1, "versions": [{"name": label, "v": 0, "train": train}]}
    }
    val = {label: trials(12, "policy_error")}
    chosen = check.select(rows, val)
    assert chosen == credit.elect(rows, val)
    assert chosen["new"] == {"standard": None, "paired": "C.0"}
    test = {label: trials(128, "success"), "B.0": trials(128, "truncated")}
    assert study.outcomes(test, chosen) == check.result(test, chosen)
    assert check.result(test, chosen)["new"] == {
        "standard": 0,
        "paired": 1,
        "gain": 1,
        "loss": 0,
        "n": 128,
    }
    with pytest.raises(ValueError, match="population"):
        check.result({**test, "G.2": test["B.0"]}, chosen)
