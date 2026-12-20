"""The learned adjustment can only change the push. Test the search without any model."""

from contextlib import closing
from dataclasses import astuple
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import sandbox
from evaluator import simulator as sim
from joint import diagnose, measure
from joint.pace import controller, run, search
from joint.pace import design as d
from joint.pace.controller import FEEDBACK, WAIT, Pace
from search import logs


@pytest.mark.parametrize(
    "values",
    [
        (True, 20, 2, 13),
        (0, 0, 2, 13),
        (0, -1, 2, 13),
        (0, 30, 7, 13),
        (0, 30, 5, 13, -21),
        (0, 30, 5, 13, 0, 25),
        (0, 30, 5, 13, 0, 10, 0, -17),
        (0, 30, 5, 13, 0, 10, 0, 0, 3),
    ],
)
def test_strategy_bounds(values):
    with pytest.raises(ValueError):
        Pace(*values)


def test_lag_uses_the_tip_and_ignores_distance_along_the_insertion_axis():
    hand = np.eye(4)
    hand[:3, 3] = [-0.25, 0.001, -0.003]
    relative = np.eye(4)
    relative[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    target = np.eye(4)
    target[:3, 3] = [1, -0.005, -0.002]
    assert np.allclose(controller.offset_mm(hand, relative, [0.1], target), [106, -1])
    target[:3, :3] = relative[:3, :3]
    assert np.allclose(controller.offset_mm(hand, relative, [0.1], target), [1250, -1])


def simulate(pace, offsets, *, update=None, missing=False):
    helper = SimpleNamespace(OPEN=1, CLOSE=-1)
    helper.fk = lambda q: q
    helper.move = lambda q, p, r, grip: p
    helper.gripper = lambda grip: "open"
    probes = []

    def sensor(obs, expected, half):
        probes.append(obs.n)
        return update(expected) if update is not None else None

    helper.track_peg = sensor
    place = controller.timed(lambda *args: ("original", False), astuple(pace), helper)
    goal = np.eye(4)
    mem = {
        "target": None if missing else goal,
        "peg_half": [0.1, 0.02, 0.02],
        "pre_R": np.eye(3),
        "rel_R": np.eye(3),
        "rel_t": np.zeros(3),
        "R_tool_trans": np.eye(3),
        "tool_pre": [-0.15, 0, 0],
        "pre_pos": np.array([-0.15, 0, 0]),
    }
    waypoints = []
    for n, offset in enumerate(offsets):
        hand = np.eye(4)
        hand[:3, 3] = [-0.15, offset / 1000, 0]
        action, done = place(SimpleNamespace(qpos=hand, n=n), mem, n, 0)
        assert not done
        waypoints.append(action)
    return waypoints, probes


def test_decision_is_made_once_and_missing_targets_do_not_activate_it():
    assert simulate(FEEDBACK, [1, 50, 100]) == (["original"] * 3, [])
    assert simulate(WAIT, [100] * 19, missing=True) == (["original"] * 19, [])


def test_fixed_controls_wait_for_the_assigned_duration_or_alignment():
    held, _ = simulate(WAIT, [0] * 19)
    assert np.allclose(held[:5], [-0.15, 0, 0])
    assert -0.15 < held[5][0] < -0.12
    assert np.allclose(held[17], [0.004, 0, 0])
    responsive, _ = simulate(FEEDBACK, [9, 6, 2] + [10] * 16)
    assert np.allclose(responsive[:2], [-0.15, 0, 0])
    assert np.allclose(responsive[2:15], held[5:18])
    slow, _ = simulate(FEEDBACK, [100] * 19)
    assert np.allclose(held, slow)


def test_extra_readings_and_bounded_travel_only_during_the_active_hold():
    plan = Pace(5, 10, 10, 9, 20, 24, 0, 0, 2)
    positions, reads = simulate(plan, [100] * 19)
    assert reads == [0, 5]
    assert np.allclose(positions[0], [-0.148, -0.03, 0])
    assert np.allclose(positions[9], [-0.13, -0.03, 0])
    assert np.allclose(positions[18], [0.004, 0, 0])

    def correct(predicted):
        result = predicted.copy()
        result[1, 3] -= 0.1
        return result

    early, reads = simulate(plan, [100] * 19, update=correct)
    assert reads == [0] and early[0][0] > -0.14
    assert np.allclose(early[8], [0.004, 0.1, 0])
    assert early[17] == "open"


def test_feature_pairs_exclude_unmeasured_targets_and_never_reuse_an_insertion():
    rows = [[0, 0], [7, 1], [10, 1], [11, 1], [20, 1], [11, 9]]
    assert d.pairs(range(6), rows, "WW--WW") == [2, 1, 3, 4]
    with pytest.raises(ValueError, match="unused matched"):
        d.pairs(range(3), rows[1:4], "W--")


def test_registered_calibration_pairs_and_new_panels_are_disjoint():
    plan = d.panels(
        logs.read(d.main.LOCK),
        logs.read(d.route.LOCK),
        logs.read(d.route.RECEIPTS["search"]),
        sandbox.identifier(d.bases()["challenger"]),
    )
    panel = plan["groups"][0]
    assert len(panel["screen"]) == 48
    assert len(panel["validate"]) == 192 and len(plan["assessment"]) == 1024
    assert len(set(panel["screen"] + panel["validate"] + plan["assessment"])) == 1264
    attempts = search.SLOTS * 48 + (len(search.FIXED) + search.FINALISTS) * 192
    assert attempts == 3072 and attempts + 7 * 1024 == 10240


def test_search_keeps_simple_controls_separate_and_mutates_two_parameters_at_once():
    for seed in range(10):
        history = []
        for slot in range(search.SLOTS):
            candidate = search.propose(history, seed)
            assert candidate == search.propose(history, seed)
            if candidate["parent"] is not None:
                parent = history[candidate["parent"]]
                assert parent["slot"] >= 2
                assert sum(x != parent["pace"][k] for k, x in candidate["pace"].items()) == 2
            history.append(
                {**candidate, "policy": f"p{slot}", "wins": 40 - slot, "errors": 0, "win_steps": 1}
            )
        assert len({str(x["pace"]) for x in history}) == 36
        finalists = search.finalists(history)
        assert [x["slot"] for x in finalists] == list(range(7))
        result = search.choose(finalists)
        assert result["learned"]["slot"] == 3 and run.preferred(result) == "parent"
        finalists[5]["wins"] = 48
        assert run.preferred(search.choose(finalists)) == "learned"


def test_fake_study_reproduces_the_entire_budget_and_returns_only_the_validated_programs():
    lock = {
        "plan": d.panels(
            logs.read(d.main.LOCK),
            logs.read(d.route.LOCK),
            logs.read(d.route.RECEIPTS["search"]),
            sandbox.identifier(d.bases()["challenger"]),
        )
    }

    class Fake:
        layouts = logs.read(d.route.RECEIPTS["search"])["layouts"]
        charged = 0

        def batch(self, panel, scenes, sources):
            self.charged += len(scenes) * len(sources)
            return {
                name: [{"win": i % 2, "steps": 90, "error": 0} for i in range(len(scenes))]
                for name in sources
            }

    book = Fake()
    choice = run.train(lock, book)
    assert book.charged == 3072
    data = run.assess(lock, {"data": choice}, book)
    assert book.charged == 10240 and data["preferred"] == "parent"
    assert list(data["policies"]) == [*d.BASES, "learned"]
    assert all(r["delta"] == 0 and r["n"] == d.TEST for r in data["comparisons"].values())


@pytest.mark.sim
def test_sandbox_preserves_the_original_first_81_commands_on_old_layouts(tmp_path):
    bases = d.bases()
    parent = bases["parent"]
    programs = [
        parent,
        bases["wait"],
        bases["feedback"],
        controller.compile_policy(parent, Pace(0, 15, 8, 10, -5, 16, -2, 0, 2)),
    ]
    assert all(program.startswith(parent) for program in programs)
    with closing(sim.make_env(sim.PEG, False)) as env:
        for scene in [20, 37]:
            outputs = []
            for i, program in enumerate(programs):
                tracked = measure.Instrument(env, tmp_path, replay=bool(i))
                episode = sandbox.run_candidate(tracked, program, seed=scene)
                assert episode.outcome in ("success", "truncated")
                outputs.append(tracked.packet(episode))
            for record in outputs[1:]:
                changed, matched = diagnose.divergence(outputs[0], record)
                assert matched and (changed is None or changed >= 82)
            assert diagnose.divergence(outputs[0], outputs[1]) == (82, True)
