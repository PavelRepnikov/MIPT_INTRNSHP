"""Training-only tie breaks are fixed per reply, including failures and empty slots."""

import pytest

from contrast import preference as pref


def version(v, results=(), effects=(), holds=()):
    signals = []
    for i in range(6):
        w = effects[i] if i < len(effects) else None
        report = {
            "run_at": 2,
            "witness_at": w,
            "effect_at": 4,
            "effect": 1 if w is not None else None,
        }
        signals.append({"hold": 0 if i in holds else None, "self": report})
    trials = [{"result": results[i] if i < len(results) else "truncated"} for i in range(6)]
    return {"name": f"C.{v}", "v": v, "train": trials, "signals": signals}


def test_training_does_not_promote_early_or_faulty_reports():
    zero = version(0)
    one = version(1, effects=(0, 2, 4))
    two = version(2, effects=(4, 3), holds=(0,))
    choice = pref.choose([two, one, zero])
    assert [choice[k] for k in ("base", "L", "S", "H")] == ["C.0", "C.1", "C.2", "C.2"]
    assert choice["scores"]["C.1"]["S"] == 1
    assert pref.choose([two, version(1, ("success",))])["L"] == "C.1"
    bad = version(1, ("invalid_action",), (4, 5), (0,))
    assert pref.training(bad)["L"] == 1 and not pref.training(bad)["H"]
    assert pref.choose([bad, zero])["L"] == "C.0"
    assert pref.choose([version(2), zero])["L"] == "C.0"


def test_validation_counts_compare_the_same_starts_and_keep_missing_denominators():
    part = pref.choose([version(0), version(1, effects=(4,))])
    common = {"slot": 1, "task": "peg", "unit": "u", "name": "C", "arm": "standard"}
    slots = [
        {**common, **part},
        {**common, "arm": "paired", "slot": 2, "name": "D", **pref.choose([])},
    ]
    units = {"u": {"panels": {"validation": list(range(12))}}}
    trials = []
    for v in range(2):
        for i in range(12):
            trials.append(
                {
                    "stage": "validation",
                    "seed": str(i),
                    "unit": "u",
                    "version": f"C.{v}",
                    "success": int(i == v),
                    "fault": int(v and i == 2),
                    "lift": int(i < v + 2),
                    "next": int(i < v),
                    "effect": str(v),
                }
            )
    trials.append({"stage": "test"})  # Ineligible for this analysis.
    rows = list(pref.evaluate(slots, trials, units))
    first = next(pref.aggregate(rows))
    assert first["changed"] == 1 and first["rule"] == "L"
    assert first["n"] == 24 and first["missing"] == 12
    assert first["success_plus"] == first["success_minus"] == 1
    assert first["L_plus"] == 11 and first["fault_plus"] == 1
    assert first["next_plus"] == first["lift_plus"] == 1
    trials[1]["seed"] = "0"
    with pytest.raises(ValueError, match="validation order"):
        list(pref.evaluate(slots, trials, units))


def test_unpaired_measurement_refused():
    with pytest.raises(ValueError, match="matched starts"):
        pref.compare([{"seed": "1"}] * 12, [{"seed": "2"}] * 12)
    with pytest.raises(ValueError, match="complete scores"):
        pref.choose([dict(version(0), train=[])])
