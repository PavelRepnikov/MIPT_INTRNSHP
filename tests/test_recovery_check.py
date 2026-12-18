import itertools
from copy import deepcopy

import numpy as np
import pytest

from evaluator import protocol as wire
from recovery import check, feedback, metrics
from recovery import protocol as p


@pytest.mark.parametrize(
    "net", [[], [0] * 12, [3, 0, -1, 2], [-2, 2, -2, -1, 0, 1], [1] * 64, [2] * 21 + [-2] * 20]
)
def test_subset_count_exact(net):
    assert check.swaps(net) == metrics.randomization(net)
    if len(net) < 9:
        outcomes = [abs(sum(seq)) for seq in itertools.product(*[(-n, n) for n in net if n])]
        assert check.swaps(net)["extreme"] == sum(t >= abs(sum(net)) for t in outcomes)


@pytest.mark.parametrize("shape", [(1, 5), (5, 1), (7, 6), (15, 21)])
def test_weighted_census_matches_registered_resampling(shape):
    rng = np.random.default_rng(445)
    options = sorted(check.OUTCOMES)
    x, y = (rng.choice(options, size=shape) for _ in range(2))
    assert check.compare(y.tolist(), x.tolist()) == metrics.compare(x, y)
    for fault in (False, True):
        original = metrics.paired({"a": x, "b": y}, "a", "b", faults=fault)
        independent = check.contrast(
            x.tolist(), y.tolist(), fault, resample=(p.SEEDS["bootstrap"], metrics.DRAWS)
        )
        for k, v in independent.items():
            assert check.same(v, original[k]), k


def test_prompt_check_rejects_hint_or_hidden_field():
    lines = "def perceive(obs, mem, tick, cycle):\n    out = None\n"
    from search import program

    source = lines.encode() + program.DRIVER.encode()
    flags = {
        i: {"peg": True, "face": True, "target": bool(i % 2), "square": False} for i in range(8)
    }
    fault = {"exception": "KeyError", "line": 2}
    fbs = [
        {
            "outcome": "policy_error",
            "fault": fault,
            "steps": 0,
            "diagnosis": {"reached": [], "first": None, "object": "unknown"},
        }
        for _ in range(8)
    ]
    trials = [{"seed": i, "feedback": fb} for i, fb in enumerate(fbs)]
    rows = [{"scene": i, "outcome": "policy_error", **fault} for i in range(8)]
    parent = {"feedback": fbs, "definitions": lines}
    assert set(wire.EXCEPTIONS) == check.EXCEPTIONS
    versions = feedback.requests(trials, source, flags)
    check.prompts(versions, parent, rows, flags)
    for arm in p.ARMS:
        other = deepcopy(versions)
        other[arm]["messages"][-1]["content"] += "\nHidden extra"
        with pytest.raises(ValueError):
            check.prompts(other, parent, rows, flags)


def test_invalid_action_can_have_a_null_exception_class():
    row = {
        "slot": "9",
        "arm": "parent",
        "index": "1",
        "scene": "123",
        "policy": "candidate",
        "outcome": "invalid_action",
        "steps": "0",
        "fault": "1",
        "exception": "",
        "line": "",
    }
    key = 9, "parent"
    fb = {"outcome": "invalid_action", "fault": {"exception": None}}

    def verify():
        check.check_series([row], {key: [123]}, {key: row}, {key: {"feedback": [fb]}})

    verify()
    row["exception"] = "TypeError"
    with pytest.raises(ValueError, match="published exception"):
        verify()
    row["exception"] = ""
    row["outcome"] = fb["outcome"] = "policy_error"
    with pytest.raises(ValueError, match="published exception"):
        verify()
