"""Boundary checks for rewind timing, matched prefixes and transfer accounting."""

import copy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import robot
from evaluator.policy import validate_action
from rewind import design, engine, motion, run, scoring
from search import logs


def example(start=0, size=6, travel=5.0):
    # The observed tip stays near the opening, even if the tool moves.
    missing = (None, None, None)
    frames = [missing] * start
    frames.extend((8 * i, [0, 0, 0], [travel * i / 5, 0, 0]) for i in range(size))
    actions = [[0.0] * 7 for _ in frames[1:]]
    for i in range(start, len(actions)):
        actions[i][0] = 0.1
    return {"axis": [1, 0, 0], "radius": 20, "frames": frames}, actions


def test_decision_is_available_only_after_five_actions():
    public, actions = example(75)
    for n in range(75, 80):
        part = {**public, "frames": public["frames"][: n + 1]}
        assert motion.warning(part, actions[:n]) is None
    assert motion.warning(public, actions) == 80
    assert motion.warning(*example(76)) is None
    assert motion.warning(*example(0, 6, 5.00001)) is None
    assert motion.warning(*example(0, 20)) == 5
    actions[-3][0] = actions[-4][0] = actions[-5][0] = 0
    assert motion.warning(public, actions) is None


def test_first_fallback_cannot_be_cherry_picked_away():
    public, actions = example(0, 8, 0)
    public["frames"][0] = (0, [0, 0, 0], None)
    assert motion.warning(public, actions) == 6  # tool advanced more than the limit
    public["frames"] = [(0, r, t) for _, r, t in public["frames"]]
    assert motion.warning(public, actions) is None
    assert motion.warning({"axis": None, "radius": None, "frames": [None] * 8}, actions) is None


def test_terminal_success_preempts_branch_and_later_wins_remain_eligible():
    public, actions = example()
    ep = {"actions": actions, "terminated": True, "truncated": False, "outcome": "success"}
    assert engine.trigger(public, ep) is None
    public, ep["actions"] = example(0, 7)
    assert engine.trigger(public, ep) == 5
    assert not scoring.eligible({"episode": ep, "end": 5})


def test_menu_is_shared_and_bounded():
    menu = motion.menu()
    assert len(set(menu)) == len(menu) == 32
    assert menu == motion.menu()
    assert [m.ticks for m in menu[:2]] == [0, 0]
    assert sum(m.refit for m in menu[2:17]) == 8
    assert sum(m.refit for m in menu[17:]) == 7
    assert all(1 <= m.ticks <= 9 and -35 <= m.shift <= 15 and 7 <= m.drive <= 30 for m in menu[2:])
    assert min(m.shift for m in menu) < 0 < max(m.shift for m in menu)


def test_centering_and_pivot_preserve_measured_point():
    hand, peg, opening = np.eye(4), np.eye(4), np.eye(4)
    hand[:3, 3] = [-0.15, 0.01, 0.04]
    peg[:3, 3] = [-0.10, 0.01, -0.01]
    half = np.array([0.10, 0.02, 0.02])
    tip = peg @ [0.10, 0, 0, 1]
    local = np.linalg.inv(hand) @ tip
    straight, centering = motion.menu()[:2]
    assert np.allclose(motion.target(straight, hand, peg, half, opening), hand)
    goal = motion.target(replace(centering, yaw=2), hand, peg, half, opening)
    assert np.allclose(goal @ local, [0, 0, 0, 1])
    r = motion.rotation([0.0, 0.0, 2.0])
    assert np.trace(r) == pytest.approx(1 + 2 * np.cos(np.deg2rad(10)))
    assert np.allclose(r.T @ r, np.eye(3))


def test_refit_loss_keeps_previous_target_and_valid_commands(monkeypatch):
    obs = SimpleNamespace(qpos=np.zeros(9))
    half = np.array([0.1, 0.02, 0.02])
    part = SimpleNamespace(half=half)
    tracker = SimpleNamespace(scene=SimpleNamespace(parts=[part]), grip=np.eye(4))
    observer = SimpleNamespace(goal=np.eye(4), track=tracker)
    for m in motion.menu():
        fits = iter([np.eye(4), None])
        monkeypatch.setattr(robot, "track_peg", lambda *_args, fits=fits: next(fits))
        policy = motion.Continuation(m, observer, obs)
        before = policy.goal.copy()
        for _ in range(m.ticks + 2):
            assert validate_action(policy(obs))[-1] == robot.CLOSE
        assert np.array_equal(before, policy.goal)
        assert policy.refitted is (False if m.refit else None)


def test_match_includes_boundary_state_and_keeps_suffix_free():
    ep = {
        "actions": [[1], [2], [3]],
        "state_hashes": ["a", "b", "c", "d"],
        "seed": 7,
        "task": "peg",
        "limit": 100,
        "layout_hash": "l",
        "reset_sensor_hash": "s",
    }
    a = {"episode": ep, "radius": 0.02, "tip": [1, 2, 3]}
    b = copy.deepcopy(a)
    b["episode"]["actions"][-1] = [7]
    b["episode"]["state_hashes"][-1] = "x"
    engine.match(a, b, 2)
    with pytest.raises(ValueError, match="commands"):
        engine.match(a, b, 3)
    b["episode"]["state_hashes"][2] = "x"
    with pytest.raises(ValueError, match="physics"):
        engine.match(a, b, 2)


def grid():
    for parent in range(10):
        for scene in range(4):
            for move in range(-1, 32):
                win = (
                    move == 0
                    or (move == 3 and parent == 0 and scene < 2)
                    or (move == 4 and parent < 2 and scene == 0)
                )
                yield {
                    "parent": parent,
                    "scene": scene,
                    "move": move,
                    "win": int(win),
                    "trigger": 60,
                    "steps": 80 if win else 100,
                    "prefix": "matched",
                    "actions": str(move),
                    "outcome": "success" if win else "truncated",
                    "nearest_mm": 0.0 if win else 8.0,
                }


def test_selection_counts_cases_then_programs_and_excludes_references():
    rows = list(grid())
    result = scoring.search(rows)
    assert result["selected"] == 4  # two different programs, same total wins as 3
    assert (result["rescued"], result["numerical"], result["beyond_references"]) == (40, 3, 0)
    for r in rows:
        if r["move"] in (3, 4) and r["win"]:
            r["win"] = 0
            r["steps"] = 100
            r["outcome"] = "truncated"
    assert scoring.search(rows)["selected"] == 2
    with pytest.raises(ValueError, match="branch set"):
        scoring.search(rows[:-1])
    with pytest.raises(ValueError, match="duplicate"):
        scoring.search(rows + [rows[-1]])


def test_paired_transfer_charges_losses_and_reuses_no_trigger():
    rows = [{"parent": 2, "scene": 3, "trigger": None, "move": -2, "win": 1}]
    for s, wins in enumerate(([1, 0, 1, 0], [0, 0, 0, 1])):
        for m, w in zip((-2, 0, 1, 7), wins, strict=True):
            rows.append({"parent": 2, "scene": s, "trigger": 60, "move": m, "win": w})
    pairs = scoring.paired(rows, [2], 7)
    assert pairs[-1]["selected"] == pairs[-1]["original"] == 1
    summary = scoring.compare(pairs, "selected", "original")
    assert summary["gains"] == summary["losses"] == 1
    assert summary["delta_pp"] == 0
    with pytest.raises(ValueError, match="coverage"):
        scoring.paired(rows[:-1], [2], 7)


def test_groups_and_schedule_come_from_disjoint_sources():
    plan = design.schedule()
    parents = plan["parents"]
    assert len({p["seed"] for p in parents}) == len({p["policy"] for p in parents}) == 21
    assert all(p["historical_warnings"] >= 4 for p in parents)
    streams = [*plan["screen"].values(), plan["assessment"]]
    assert len(set().union(*streams)) == sum(map(len, streams))
    assert set(plan["assessment"]).isdisjoint(design.blocked()[0])
    cases = [(p, i) for p in range(1, 11) for i in plan["screen"][str(p)][:4]]
    lock = {"plan": plan}
    _, jobs = run.jobs("search", lock, {"screen": {"data": {"cases": cases}}})
    assert len(jobs) == 1320
    assert len({(p, s, m) for p, s, m, _ in jobs if m >= 0}) == 1280


def test_tampered_or_incomplete_record_is_rejected(tmp_path):
    path = tmp_path / "1.json"
    logs.write(path, {"binding": "abc", "interruptions": 1})
    with pytest.raises(ValueError, match="completed"):
        run.load(path, "abc")
    logs.write(path, {"binding": "abc", "result": {"seed": 123}})
    assert run.load(path, "abc") == {"seed": 123}
    with pytest.raises(ValueError, match="completed"):
        run.load(path, "different")
    path.write_text(path.read_text().replace("123", "122"))
    with pytest.raises(ValueError, match="Corrupt"):
        run.load(path, "abc")


@pytest.mark.sim
def test_rewind_repeats_rehearsal(tmp_path):
    engine.rehearse(tmp_path)
