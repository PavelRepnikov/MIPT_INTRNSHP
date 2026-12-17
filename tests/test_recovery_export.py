from copy import deepcopy

from recovery import export, metrics


def test_layout_categories_are_exhaustive():
    assert export.availability({}) == "unknown"
    assert export.availability({"target": True, "square": True}) == "default"
    assert export.availability({"target": False, "square": False}) == "neither"
    assert export.availability({"target": False, "square": True}) == "alternate"


def test_one_confirmatory_p_value_for_eight_effects():
    block = {
        "slot": 12,
        "partial": True,
        "missing_target": False,
        "gate": {"usual": "adopt", "context": "adopt", "masked": "no_reduction"},
        "test": {
            "parent": ["policy_error"],
            "usual": ["truncated"],
            "context": ["success"],
            "masked": ["interrupted"],
        },
        "diagnostic": {arm: ["truncated"] * 8 for arm in export.p.OPTIONS},
    }
    other = deepcopy(block)
    other["slot"] = 13
    other["test"]["context"] = ["truncated"]
    summary = metrics.estimate([block, other])
    effects = list(export.effects(summary))
    assert len(effects) == 8
    assert [item["contrast"] for item in effects if item["primary_p"] is not None] == ["primary"]
    assert effects[0]["effect_pp"] == 50
    assert effects[1]["endpoint"] == "fault"
    assert summary["deployed"]["masked"]["faults"] == 2
    assert summary["direct"]["masked"]["no_observation"] == 2
