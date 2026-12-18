from types import SimpleNamespace

import pytest

from recovery.transfer import design as d
from recovery.transfer import observations, replay


def test_partial_screen_and_individual_test_interruption():
    assert observations.expand([], True) == ("interrupted",) + ("unavailable",) * 19
    assert observations.expand(["truncated"] * d.M, True) == ("truncated",) * d.M
    with pytest.raises(ValueError):
        observations.expand(["truncated"] * d.M, False)
    assert (
        observations.expand(["interrupted"] + ["success"] * (d.N - 1), False).count("success")
        == d.N - 1
    )


def test_repeat_keeps_original_assignment_and_reports_counterfactual_changes():
    base = ["success", "policy_error"] + ["truncated"] * 18
    pair = {
        "study": "example",
        "selected": dict.fromkeys(d.ARMS, None),
        "rows": [{"priority": 1, "arm": "draft", "name": "policy001"}],
    }
    study = SimpleNamespace(
        pairs={1: pair},
        series=lambda *_: SimpleNamespace(outcomes=tuple(base)),
        assignments={1: {"entries": ["recipient", "draft"]}},
        deployment=lambda *_: "policy00",
    )
    screen = {(1, "policy000"): base.copy(), (1, "policy001"): ["success"] + ["truncated"] * 19}
    repeated = {"screen": screen, "test": {(1, "policy00"): base}}
    result = replay.estimates(study, repeated)
    assert result["screen_assignment_check"] == {"same": 3, "changed": 1}
    totals = result["fresh_with_original_choices"]["example"]
    assert totals["recipient"] == totals["draft"] == {"insertions": 1, "faults": 1, "missing": 0}
    screen[1, "policy000"][0] = "truncated"
    assert replay.estimates(study, repeated)["screen_assignment_check"] == {"recipient_changed": 4}
    screen[1, "policy001"][0] = "interrupted"
    assert replay.estimates(study, repeated)["screen_assignment_check"] == {"unverified": 4}
