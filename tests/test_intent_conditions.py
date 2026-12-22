"""A sole missed condition is a statement about one frame, never a splice of several."""

import io
import json
from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from intent import check, conditions


def case(task, steps, marks="", *, outcome="truncated"):
    return {
        "repeat": "2",
        "arm": "audit",
        "task": task,
        "index": "0",
        "seed": "23",
        "record": "a" * 64,
        "steps": str(steps),
        "outcome": outcome,
        "version": "example.0",
        "milestones": marks,
    }


def test_depth_matches_single_precision_and_boundaries_differ_between_tasks():
    head = np.array([-0.015, -0.032, 0.032], dtype=np.float32)
    assert conditions.peg_margins(head, float(head[2])) == [0.0, 0.0, 0.0]
    assert all(check.condition_flags("peg", [0.0, 0.0, 0.0]))
    assert check.condition_flags("assembly", [0.0, -0.01, -0.01, True, True]) == (
        False,
        True,
        True,
        True,
        True,
    )
    head[0] = np.nextafter(head[0], np.float32(-1))
    assert conditions.peg_margins(head, float(head[2]))[0] > 0
    with pytest.raises(ValueError, match="finite geometry"):
        check.condition_flags("peg", [float("nan"), 0.0, 0.0])
    with pytest.raises(ValueError, match="two release flags"):
        check.condition_flags("assembly", [0.0, 0.0, 0.0, 1, 1])


def test_excess_is_conditioned_on_other_axes_and_same_step():
    episode = case("peg", 5, "lifted=3")
    points = [
        [0.010, 0.0, 0.0],
        [0.001, 0.030, -0.01],
        [0.0, 0.004, 0.0],
        [0.020, 0.0, 0.0],
        [0.020, -0.04, -0.01],
    ]
    t = check.condition_episode(episode, points)
    assert (t["all_depth_mm"], t["all_only_depth"]) == (10.0, 1)
    assert (t["after_depth_mm"], t["after_only_depth"]) == (20.0, 4)
    assert t["after_only_y"] == 3 and t["all_only_z"] is None
    assert t["all_success"] is None and t["after_lateral"] == 4 and t["after_deep"] == 3
    assert check.condition_counts([t])["peg/audit/after"]["only"] == {"depth": 1, "y": 1, "z": 0}
    bad = [*points[:-1], [0.0, 0.0, 0.0]]
    with pytest.raises(ValueError, match="native criterion"):
        check.condition_episode(episode, bad)
    assert check.condition_episode({**episode, "outcome": "success"}, bad)["after_success"] == 5


def test_native_d2_mapping_uses_a_moving_base_and_two_releases():
    native = SimpleNamespace(
        obj_body_id={"base": 1, "piece_1": 0, "piece_2": 2},
        piece_1=1,
        piece_2=2,
        _free=lambda piece: piece == 1,
        sim=SimpleNamespace(
            data=SimpleNamespace(
                body_xpos=np.array([[0.0, 0.0, 0.4], [0.05, 0.0, 0.8], [0.0, 0.01, 0.905]])
            )
        ),
    )
    reading = conditions.assembly_margins(native)
    assert reading[:3] == pytest.approx([0.03, -0.01, 0.005])
    assert reading[3:] == [True, False]


def test_insert_loss_and_recovery_only_use_the_first_interval_for_inclusion():
    steps = [
        [-0.01, 0.03, 0.01, True, True],
        [-0.01, 0.004, -0.01, True, False],
        [-0.01, -0.01, -0.01, True, False],
        [0.02, -0.01, -0.01, True, True],
        [-0.01, 0.02, -0.01, True, True],
    ]
    marks = "first_piece_assembled=1 lost_insert=4 piece_2_lifted="
    for at in (1, 2, 3, 4, 5):
        row = check.condition_episode(case("assembly", 5, marks + str(at)), steps)
        assert row["checkpoint"] == (at if at in (2, 3) else None)
        assert row["all_only_free_cap"] == 3
        assert row["all_only_insert_xy"] == 4
        if at == 2:
            assert row["after_insert_xy_cap"] == 3
            assert row["after_only_cap_xy"] == 5
            assert row["after_cap_xy_mm"] == 20
            assert row["after_insert_free_cap"] == 5
            assert row["after_insert_cap_position"] == 3
    with pytest.raises(ValueError, match="first placement"):
        check.condition_episode(case("assembly", 5, "first_piece_assembled=1"), steps)
    last = [*steps, [-0.01, -0.01, -0.01, True, True]]
    win = check.condition_episode(case("assembly", 6, marks + "2", outcome="success"), last)
    assert win["after_success"] == 6


def test_every_constellation_and_conjunction_in_one_step():
    for task, names in check.TERMS.items():
        for key in product([True, False], repeat=len(names)):
            statuses = [-0.01 if x else 0.01 for x in key[:3]] + list(key[3:])
            first = task == "assembly" and key[0] and key[3]
            sample = case(
                task,
                1,
                "first_piece_assembled=1" if first else "",
                outcome="success" if all(key) else "truncated",
            )
            row = check.condition_episode(sample, [statuses])
            for i, term in enumerate(names):
                assert bool(row["all_only_" + term]) == (not key[i] and sum(key) == len(names) - 1)
            for k, indices in check.COMBINATIONS[task].items():
                assert bool(row["all_" + k]) == all(key[i] for i in indices)


def test_archive_rejects_reordering_missing_steps_and_silent_truncation():
    sample = case("peg", 2, "lifted=2", outcome="policy_error")
    encoded = {"record": sample["record"], "values": [[0.05, -0.015, 0.001], [0.09, 0.0, 0.0]]}

    def read(record):
        return list(check.condition_rows([sample], io.StringIO(json.dumps(record))))

    original = read(encoded)
    assert check.condition_counts(original)["peg/audit/after"]["faults"] == 1
    with pytest.raises(ValueError, match="same assignment"):
        read({**encoded, "record": "b" * 64})
    with pytest.raises(ValueError, match="trajectory length"):
        read({**encoded, "values": encoded["values"][:1]})
    with pytest.raises(ValueError):
        list(check.condition_rows([sample], io.StringIO("")))
