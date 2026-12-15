"""A change of programs never modifies a controller or crosses search archives."""

from types import SimpleNamespace

import pytest

from report import route_plan as plan


def test_a_candidate_has_to_be_complete_and_pass_both_probes():
    commands = [
        {
            "job": f"{plan.TASK}/17/fresh",
            "policy": p,
            "frame": frame,
            "outcome": "policy_error" if frame == 5 and p == "main" else "valid",
        }
        for frame in (0, 1, 5)
        for p in ("main", "backup")
    ]
    assert plan.warnings(commands) == {"main": True, "backup": False}
    with pytest.raises(ValueError, match="Missing"):
        plan.warnings(commands[:-1])
    with pytest.raises(ValueError, match="Repeated"):
        plan.warnings(commands + commands)


def test_native_wins_then_progress_then_earliest_slot():
    job = SimpleNamespace(key="job", repetition=1)

    def row(slot, wins, progress):
        return {
            "policy": f"p{slot}",
            "slot": slot,
            "status": "evaluated",
            "successes": wins,
            "progress": progress,
            "behavior": f"b{slot}",
        }

    rows = [
        row(1, 5, 0),
        row(2, 1, 10),
        row(3, 2, 2),
        row(4, 2, 3),
        row(5, 2, 3),
        {"status": "failed"},
    ]
    flags = {"p1": True, "p2": False, "p3": False, "p4": False, "p5": False}
    chosen = plan.choose(job, rows, rows[0], flags)
    assert chosen["alternative"]["slot"] == 4 and chosen["changed"]
    assert chosen["original"]["policy"] == "p1"
    for flagged in [dict.fromkeys(flags, True), dict.fromkeys(flags, False)]:
        keep = plan.choose(job, rows, rows[0], flagged)
        assert keep["alternative"] == keep["original"] and not keep["changed"]
    with pytest.raises(ValueError, match="Wrong"):
        plan.choose(job, rows, {**rows[0], "slot": 2}, flags)


def test_board_exclusions_are_by_identity():
    from benchmarks import splits
    from evaluator.kits import KIT_COUNT
    from report import rank_plan
    from search import logs
    from study import design

    boards = plan.layouts()
    blocked = set(plan.PILOTS) | set(logs.read(rank_plan.PLAN)["panels"][plan.TASK])
    for panel in design.main_plan()["panels"][plan.TASK].values():
        blocked.update(panel)
    ids = {b["board"] for b in boards}
    assert ids.isdisjoint({splits.kit_for_seed(s, KIT_COUNT) for s in blocked})
    assert len(boards) == len(ids) == 80
    assert {b["shape"] for b in boards} == set(range(20)) - {11, 16}
    assert all(0 <= b["seed"] < 128 for b in boards)
