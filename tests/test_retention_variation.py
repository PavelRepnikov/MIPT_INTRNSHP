import pytest

from retention import variation


def sample():
    rows = [
        {
            "unit": "case-03/repeat-01",
            "case": 3,
            "repeat": 1,
            "task": "assembly",
            "arm": "hold",
            "stage": "fork",
            "outcome": "truncated",
            "seed": 17,
            "index": 1,
            "v": v,
            "version": f"E.{v}",
            "record": str(v),
            "own": [None, 1, None][v],
            **{m: int(v > 0 and m == "lift") for m in variation.PHYSICAL},
        }
        for v in range(3)
    ]
    signals = {str(i): {"paired": "1", "dedicated_flag": s} for i, s in enumerate(("0", "1", ""))}
    return rows, {1: [0], 2: [None]}, signals


def test_same_scene_and_explicit_counterexample():
    rows, offsets, probes = sample()
    t = variation.triple(rows[::-1], offsets, probes)
    assert t["motion"] and t["lift"] and not t["H"]
    assert t["any_own"] and not t["own"] and t["dedicated"] == 1
    assert t["lift_and_dedicated"] and not t["lift_and_own"]
    probes["2"]["paired"] = "0"
    assert variation.triple(rows, offsets, probes)["dedicated"] is None
    rows[0]["own"] = 0
    assert variation.triple(rows, offsets, probes)["own"] == 1
    rows[1]["seed"] = 90
    with pytest.raises(ValueError, match="same scene"):
        variation.triple(rows, offsets, probes)


def test_partial_is_not_a_measured_failure():
    rows, offsets, probes = sample()
    t = variation.triple(rows, offsets, probes)
    rows[0]["outcome"] = "interrupted"
    missing = variation.triple(rows, offsets, probes)
    assert missing["motion"] is missing["lift"] is None
    stats = variation.summarize([t, missing])["fork"]["assembly"]
    assert stats["lift"] == {"n": 1, "triples": 1, "answers": 1, "eligible": 1}
    assert stats["complete"]["n"] == 2 and stats["complete"]["triples"] == 1


def test_placement_is_assembly_only():
    rows, offsets, probes = sample()
    rows[0]["placement_kept"] = 1
    assert variation.triple(rows, offsets, probes)["placement_kept"] == 1
    for row in rows:
        row["task"] = "peg"
        for field in variation.ASSEMBLY:
            del row[field]
    event = variation.triple(rows, offsets, probes)
    assert all(event[m] is None for m in variation.ASSEMBLY)
