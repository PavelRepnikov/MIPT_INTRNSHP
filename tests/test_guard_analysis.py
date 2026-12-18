from copy import deepcopy

import pytest

from guard import accounting, analysis, check, planning, sourcecheck
from guard.case import design
from guard.scoring import GAP, WIN
from guard.sourcecheck import digest

MISS = "truncated"
FAULT = "policy_error"


def episode(key, value, policy="a", index=1):
    return {
        "scene": index,
        "outcome": value,
        "policy": policy,
        "exception": "KeyError" if value == FAULT else None,
        "line": 151 if value == FAULT else None,
        "index": index,
        "steps": 100 if value == MISS else 10,
        "motion": digest(key),
        "prefix": digest(key),
        "rounded": 0,
        "elapsed_s": 0.1,
        "policy_s": 0.011,
        "near": 4,
        "grasped": 5,
        "lifted": None,
        "entered": None,
    }


def panels():
    parent = [episode(1, WIN), episode(2, FAULT, index=2), episode(3, MISS, index=3)]
    opened = [episode(4, MISS, "b"), episode(5, WIN, "b", 2), episode(6, WIN, "b", 3)]
    guarded = [{**r, "policy": "c"} for r in [parent[0], opened[1], parent[2]]]
    return parent, opened, guarded, ["both", "square", "default"]


def test_observation_level_cost_and_paired_gains():
    parent, opened, guarded, tags = panels()
    guarded[0]["policy_s"] += 0.21
    result = analysis.one_case({"parent": parent, "open": opened, "guard": guarded}, tags)
    assert result["skill_preserving_recovery"]
    assert result["examples"] == {"recovery": 2, "protected": 1, "blocked": 3, "miss": None}
    assert result["routing_cost"]["paired"] == 3
    assert result["routing_cost"]["mean_change_ms"] == pytest.approx(70)
    assert result["routing_cost"]["median_change_ms"] == 0
    assert result["transitions"]["open"] == {
        "matched": 3,
        "incomplete": 0,
        "both": 0,
        "neither": 0,
        "gain": 2,
        "loss": 1,
        "present": 0,
        "missing": 1,
    }
    assert result["work"]["guard"]["milestones"]["grasped"] == 3


def test_no_stratum_imputed_to_fully_missing_layout():
    parent, opened, guarded, tags = panels()
    values = {"parent": parent, "open": opened, "guard": guarded}
    for seq in values.values():
        seq.append({"outcome": GAP, "policy": "xx"})
    result = analysis.one_case(values, tags + [None])
    assert result["skill_preserving_recovery"] is None
    assert sum(r["guard"]["assigned"] for r in result["strata"].values()) == 3
    assert result["routing"]["incomplete"] == 1
    guarded[3] = guarded[0]
    with pytest.raises(ValueError, match="unknown reset"):
        analysis.one_case(values, tags + [None])


def test_parent_level_failures_not_hidden_by_aggregating_conversions():
    parent, opened, guarded, tags = panels()
    a = {"parent": parent, "open": opened, "post": guarded, "wrapped": guarded, "focused": guarded}
    b = dict.fromkeys(planning.LABELS, parent)
    groups = []
    for i, rec in enumerate((a, b), 1):
        ids = {k: seq[0]["policy"] for k, seq in rec.items()}
        groups.append(
            {
                "slot": i,
                "entries": ids,
                "sources": {k: "parent" if v == "a" else k for k, v in ids.items()},
            }
        )
    r = analysis.comparison(groups, {1: a, 2: b}, {1: "x", 2: "x"}, tags, intervals=False)
    m = r["programs"]["focused"]
    assert (
        m["adopted"]
        == m["complete_repair"]
        == m["with_conversion"]
        == m["exact_with_conversion"]
        == 1
    )
    assert m["assessable"] == 2
    assert (
        r["protected"]["focused"]["matched_shared"]
        == r["protected"]["focused"]["matched_separate"]
        == 2
    )
    assert r["estimates"]["families"] == 1
    assert r["estimates"]["success"]["focused-open"]["ties"] == 2
    assert r["transitions"]["focused-open"]["gain"] == r["transitions"]["focused-open"]["loss"] == 1
    assert r["routing"]["prevented_loss"] == r["routing"]["blocked_gain"] == 1
    assert r["examples"] == {
        "recovery": [1, 2],
        "protected": [1, 1],
        "blocked": [1, 3],
        "lost": None,
    }


def test_independent_eligibility_checked_against_source_bounds():
    raw = "line\n" * 151 + sourcecheck.DRIVER
    series = [episode(s, value, index=s) for s, value in enumerate([WIN, FAULT] + [MISS] * 6, 1)]
    flags = {s: "both" for s in range(1, 9)}
    assert accounting.eligibility(series, raw, flags, 1) == "no_qualifying_error"
    flags[2] = "neither"
    assert accounting.eligibility(series, raw, flags, 1) == "eligible"
    assert accounting.eligibility(series, raw[5:], flags, 1) == "no_qualifying_error"
    assert accounting.eligibility(series, raw, flags, 3) == "win_not_reproduced"
    assert accounting.eligibility(series[:7], raw, flags, 1) == "incomplete"


@pytest.mark.parametrize("recorded", [[], [MISS], [FAULT] * 7, [WIN] * 8])
def test_unpaid_tail_is_distinct_from_interrupted_attempt(recorded):
    seq = [{"outcome": o} for o in recorded]
    result = accounting.outcomes(seq, "program")
    assert result[: len(seq)] == recorded
    if len(recorded) < 8:
        assert result[len(seq)] == GAP and result.count("unavailable") == 7 - len(seq)
    assert accounting.outcomes([], None) == ["unavailable"] * 8


def test_byte_checker_reconstructs_both_fixed_programs_and_refuses_a_second_edit():
    from guard import branch, export
    from search import program

    table = design.policies()
    part = branch.definition(program.validate(program.definitions(table["open"]).decode())).decode()
    data = {
        "span": export.span(table["parent"]),
        "sources": {k: v.decode() for k, v in table.items()},
        "definition": part,
    }
    lock = sourcecheck.read(design.LOCK)
    sourcecheck.fixed(lock, data)
    copy = deepcopy(data)
    copy["sources"]["guard"] += "\n"
    with pytest.raises(ValueError, match="policy bytes"):
        sourcecheck.fixed(lock, copy)
    copy["definition"] = "def grasp(obs):\n    pass\n"
    with pytest.raises(ValueError, match="perception offsets"):
        sourcecheck.fixed(lock, copy)


@pytest.mark.parametrize(
    "change",
    [
        {"state": digest("other")},
        {"rounded": 1},
        {"policy_s": float("nan")},
        {"grasped": 110},
        {"steps": 101},
        {"reset": digest("different")},
    ],
)
def test_mixed_starts_or_invalid_measurements_fail_closed(change):
    row = episode(1, WIN)
    row.update(
        layout=digest(2), state=digest(3), record=digest(4), reset=digest(5), raw_sensor=digest(5)
    )
    frame = {"sensor": row["reset"], "reset": digest([{}, row["layout"], row["state"]])}
    check.check_record(row, frame, row["layout"], {})
    with pytest.raises(ValueError, match="trial and frame binding"):
        check.check_record({**row, **change}, frame, row["layout"], {})
