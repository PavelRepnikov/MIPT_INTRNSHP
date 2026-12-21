"""Independent observations of where the two alternatives diverged."""

import pytest

from lessons import probe


def test_select_first_changed_command_before_equal_starts_and_length_only():
    row = {
        "versions": [
            {"train": [{"steps": n} for n in values]}
            for values in ((0, 11, 45, 11, 10), (0, 10, 45, 8, 7))
        ],
        "first_move_diff": [[None, 10, None, 3, 4]],
    }
    assert probe.choose(row) == (3, 3)
    row["first_move_diff"] = [[None, 10, None, 8, 7]]
    assert probe.choose(row) == (1, None)
    row["versions"][1]["train"] = [{"steps": 0}] * 5
    assert probe.choose(row) == (None, None)


def test_lone_condition_and_alt_are_not_confused_with_mixed_read_sites():
    data, sites = probe.mark("""
def act(obs):
    if V == 1:
        return [0]*7
    return [1 if V==2 else 0]*7
""")
    assert [s["kind"] for s in sites] == ["eq1", "entered", "eq2"]
    assert data.count(b"__seen_v(") == 4
    info = probe.interpret(
        {
            "sites": sites,
            "status": "matched",
            "steps": 2,
            "events": [[0, 255, 0, 0, 0, 0, 0, 0], [1, 255, 3, 0, 0, 0, 0, 0]],
        }
    )
    assert info["direct_one_site"] and info["entered"] and info["condition_at"] == 1
    assert not info["sites"][2]["steps"]
    _, sites = probe.mark("def act(obs): return [V if 1 == V else 0]*7")
    info = probe.interpret({"sites": sites, "events": [], "status": "diverged"})
    assert not info["direct_one_site"] and info["entered"] is None
    with pytest.raises(ValueError):
        probe.interpret({"sites": sites, "events": [[]], "status": "diverged"})
    with pytest.raises(ValueError):
        probe.interpret(
            {
                "sites": sites,
                "steps": 1,
                "events": [[0, 255, 32, 0, 0, 0, 0, 0]],
                "status": "matched",
            }
        )


def test_unknown_predicates_and_non_executed_comparisons():
    code, sites = probe.mark("def act(obs): return [0 if V != 1 else 1]*7")
    assert code and [s["kind"] for s in sites] == ["other"]
    info = probe.interpret(
        {"sites": sites, "steps": 1, "events": [[0, 255, 1, 0, 0, 0, 0, 0]], "status": "matched"}
    )
    assert info["read"] and info["entered"] is None and info["condition"] is None
    assert probe.mark("def act(obs):return [0]*7") == (None, [])
    assert probe.mark("def act(obs):return [" + "+".join(["V"] * 66) + "]*7") == (None, [])
    _, sites = probe.mark("def act(obs):return [0 if V==1 and bool(mem) else 1]*7")
    info = probe.interpret(
        {"sites": sites, "steps": 1, "events": [[0, 255, 0, 0, 0, 0, 0, 0]], "status": "matched"}
    )
    assert info["condition"] is False and info["entered"] is None
