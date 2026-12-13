"""Checks for the three repair conditions. No model requests are made."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from evaluator import robot, vision
from evaluator import simulator as sim
from evaluator.vision.geometry import pose, turn
from search import engine, evaluation, logs, population, program
from search.__main__ import dispatch, parser
from search.repair import clearance, kits, rules, tools, tracking
from search.repair.geometry import Scene, box
from tests.test_search import HOLD, PHASES, mock_search, source

CLOSE = "return robot.gripper(robot.CLOSE), True"


def change(phase, body=CLOSE, base=None):
    text = base or source()
    head = f"def {phase}(obs, mem, tick, cycle):\n    "
    return text.replace(head + HOLD, head + body)


@pytest.mark.parametrize("phase", PHASES)
def test_only_selected_body_can_change(phase):
    parent = program.validate(source())
    code = change(phase)
    other = next(f for f in PHASES if f != phase)
    edited = program.validate("# any comment\n" + code, anchor=parent.source, allowed=phase)
    assert edited.source.decode() == code + "\n" + program.DRIVER
    assert edited.changed == [phase]
    with pytest.raises(ValueError, match="Change only"):
        program.validate(change(other, base=code), anchor=parent.source, allowed=phase)
    with pytest.raises(ValueError, match="Change only"):
        program.validate(source() + "\n# no change", anchor=parent.source, allowed=phase)
    with pytest.raises(ValueError, match="expected plain"):
        program.validate(
            code.replace("tick, cycle", "tick, n", 1), anchor=parent.source, allowed=phase
        )
    with pytest.raises(ValueError, match="top-level"):
        program.validate(code + "\ndef helper(): return 1", anchor=parent.source, allowed=phase)
    with pytest.raises(ValueError, match="parent"):
        program.validate(code, allowed=phase)


def test_locked_helpers_preserved_and_driver_replaced_by_host():
    base = source(
        "def helper():\n        return robot.OPEN\n    return robot.gripper(helper()), True"
    )
    parent = program.validate(base)
    proposed = change("grasp", base=base)
    pretty = proposed.replace("def helper():", "def helper( ): # harmless")
    assert (
        program.validate(pretty, anchor=parent.source, allowed="grasp").source.decode()
        == proposed + "\n" + program.DRIVER
    )
    with pytest.raises(ValueError, match="perceive"):
        program.validate(
            proposed.replace("return robot.OPEN", "return robot.CLOSE"),
            anchor=parent.source,
            allowed="grasp",
        )
    with pytest.raises(ValueError, match="driver"):
        program.validate(proposed, anchor=parent.source + b"extra", allowed="grasp")


def trial(seed, phase="place", *, result="redirect", stable=True, success=False):
    return {
        "seed": seed,
        "feedback": {
            "outcome": "success" if success else "truncated",
            "diagnosis": {
                "reached": list(PHASES),
                "first": phase,
                "stable": stable,
                "clearance": {"result": result},
            },
        },
    }


def test_earliest_repeated_failure_and_strict_majority():
    batch = [trial(0), trial(1), trial(2, result="ik_inconclusive"), trial(3, stable=False)]
    verdict = rules.review(batch)
    assert verdict["phase"] == "place" and verdict["grasp_votes"] == 2
    assert rules.permission("clearance", verdict) == "place"  # 2/4, including abstentions
    batch.extend([trial(4), trial(5, None), trial(6, success=True)])
    verdict = rules.review(batch)
    assert verdict["grasp_votes"] == 3 and verdict["redirect"] and verdict["uncertain"] == 1
    assert verdict["first_failures"]["place"] == 5
    assert verdict["reached"]["place"] == 7
    assert [rules.permission(c, verdict) for c in rules.CONDITIONS] == [None, "place", "grasp"]
    assert rules.review([trial(1)])["phase"] is None
    assert not rules.review([trial(1), trial(2, result="occluded")])["redirect"]
    assert rules.review(batch + [trial(7, "transport")])["redirect"]
    for first in ("transport", "grasp", "perceive"):
        batch.extend([trial(len(batch), first), trial(len(batch) + 1, first)])
        verdict = rules.review(batch)
        assert not verdict["redirect"] and verdict["phase"] == first
    with pytest.raises(ValueError, match="Repeated configuration"):
        rules.review([trial(1), trial(1)])


def test_signed_box_margin_rotations_and_unions():
    unit = box([0, 0, 0], [0.5, 0.5, 0.5])
    poses = np.stack([pose([x, 0, 0]) for x in (0.0, 0.9, 1.0, 1.4)])
    np.testing.assert_allclose(
        clearance.separation(poses, [unit], [unit]), [-1, -0.1, 0, 0.4], atol=1.0e-10
    )
    angled = box([1.3, 0, 0], [0.5, 0.5, 0.5], turn(np.pi / 4))
    got = clearance.separation(poses[:1], [unit], [unit, angled])
    assert got[0] == -1
    got = clearance.separation(poses[:1], [unit], [angled])
    assert got[0] == pytest.approx(0.8 - np.sqrt(0.5))


def test_skew_box_margins_against_independent_convex_hulls():
    """Compare with the facet distances of the Minkowski difference."""
    from itertools import product

    from scipy.spatial import ConvexHull
    from scipy.spatial.transform import Rotation

    rng = np.random.default_rng(202601)
    signs = np.array(list(product([-1, 1], repeat=3)))

    def rotation():
        return Rotation.random(random_state=rng).as_matrix()

    def part():
        return box(rng.uniform(-0.05, 0.05, 3), rng.uniform(0.003, 0.06, 3), rotation())

    def corners(b, at):
        frame = at @ b.transform
        return (signs * b.half) @ frame[:3, :3].T + frame[:3, 3]

    moving = [part() for _ in range(3)]
    walls = [part() for _ in range(4)]
    poses = np.stack([pose(rng.uniform(-0.1, 0.1, 3), rotation()) for _ in range(24)])
    reference = []
    for at in poses:
        margins = []
        for a, b in product(moving, walls):
            difference = corners(a, at)[:, None] - corners(b, np.eye(4))
            planes = ConvexHull(difference.reshape(-1, 3)).equations
            margins.append(planes[:, -1].max())
        reference.append(min(margins))
    assert min(reference) < 0 < max(reference)
    got = clearance.separation(poses.reshape(4, 6, 4, 4), moving, walls)
    np.testing.assert_allclose(got, np.reshape(reference, (4, 6)), atol=1e-10)


def _peg():
    grip = turn(np.pi, 0)
    start = pose([0.1, -0.2, 0.02])
    goals = tuple(pose([0, 0, 0.1], turn(i * np.pi / 2, 0)) for i in range(4))
    walls = tuple(box([0.1, s * 0.0615, 0.1], [0.1, 0.0385, 0.10]) for s in (-1, 1)) + tuple(
        box([0.1, 0, 0.1 + s * 0.0615], [0.1, 0.10, 0.0385]) for s in (-1, 1)
    )
    scene = Scene(
        "peg",
        start,
        (box([0, 0, 0], [0.1, 0.02, 0.02]),),
        goals,
        walls,
        ((-0.05, 0.0, 0.0),),
        goals[0][:3, 3],
    )
    return scene, pose([0.035, 0, 0], grip)


def test_real_geometry_and_endpoint_requirements():
    scene, grasp = _peg()
    poses = []

    def solve(q, p, r):
        poses.append((q, p, r))
        return q

    def assess(fit=scene, hand=grasp):
        return clearance.assess(fit, hand, 0.040, SimpleNamespace(ik=solve), 1, 2)

    result, calls = assess()
    assert result["result"] == "redirect" and result["observed_max_mm"] < -3
    assert result["alternatives"][0]["worst_mm"] > 3
    assert calls == len(poses) == 14 and [q for q, _, _ in poses] == [1] + 13 * [2]
    np.testing.assert_allclose(poses[0][1], [0.05, -0.2, 0.02])
    np.testing.assert_allclose(poses[1][1], [-0.05, 0, 0.1])
    # Even one collision-free symmetric orientation defeats the blockage claim.
    extra = pose([-0.3, 0, 0])
    assert assess(replace(scene, goals=scene.goals + (extra,)))[0]["result"] == "not_blocked"
    # Moving the grip back from the lip leaves clearance without redirecting.
    assert assess(hand=pose([-0.05, 0, 0], grasp[:3, :3]))[0]["result"] == "not_blocked"
    for missing in ("ambiguous_recess", "frame_shifted", "ring_uncertain"):
        assert assess(replace(scene, uncertainty=missing)) == ({"result": missing}, 0)
    for endpoint in (1, 2):
        bad = SimpleNamespace(ik=lambda q, p, r, skip=endpoint: None if q == skip else q)
        verdict, n = clearance.assess(scene, grasp, 0.040, bad, 1, 2)
        assert verdict["result"] == "ik_inconclusive"
        assert n == (1 if endpoint == 1 else 5)


def test_camera_aware_peg_check_covers_both_current_and_alternative_grips():
    scene, grasp = _peg()
    scene.alternatives = ((-0.05, 0, 0), (-0.075, 0, 0))
    kinematics = SimpleNamespace(ik=lambda q, p, r: q)

    def assess(offset, camera):
        hand = pose([offset, 0, 0], grasp[:3, :3])
        return clearance.assess(scene, hand, 0.04, kinematics, 1, 2, camera=camera)

    original, zero = assess(-0.03, False)
    assert original["result"] == "not_blocked" and zero == 0
    measured, calls = assess(-0.03, True)
    assert measured["result"] == "redirect" and calls == 14
    assert measured["alternatives"][0]["worst_mm"] < 0
    assert measured["alternatives"][1]["reachable"]
    assert assess(-0.075, True)[0]["result"] == "not_blocked"


def test_no_mixing_alternatives_across_perturbations(monkeypatch):
    scene, grasp = _peg()
    scene.alternatives += ((-0.07, 0.0, 0.0),)

    def split(poses, parts, walls):
        if poses[0, 0, 0, 3] > 0:
            return -np.ones(poses.shape[:2])
        out = np.ones(poses.shape[:2])
        out[1 if poses[0, 0, 0, 3] < -0.06 else 2, :] = 0
        return out

    monkeypatch.setattr(clearance, "separation", split)
    result, calls = clearance.assess(scene, grasp, 0.04, None, None, None)
    assert calls == 0 and result["result"] == "no_clear_alternative"


@pytest.mark.parametrize("fault", ["slip", "lost", "occluded"])
def test_uncertain_transport_cannot_supply_a_vote(fault):
    scene, grasp = _peg()
    obj = tracking.Track(scene)
    obj.approached = obj.lifted = obj.placed = True
    obj.last = grasp
    setattr(obj, fault, True)
    result, calls = obj.result(None)
    assert result["first"] == "place" and not result["stable"]
    assert result["clearance"]["result"] in ("slip", "occluded")
    assert calls == 0


def test_reach_is_separate_from_success_or_missing_vision():
    scene, _ = _peg()
    assert tracking.Track(None).conclusion()[0] is None
    state = tracking.Track(scene)
    assert state.conclusion()[0] == "perceive"
    state.approached = True
    assert state.conclusion()[0] == "grasp"
    state.lifted = True
    state.accepted = 2
    assert state.conclusion()[0] == "transport"
    state.occluded = True
    assert state.conclusion()[0] is None
    state.lost = True
    assert state.conclusion() == (None, "release_after_occlusion")
    state.occluded = False
    assert state.conclusion() == ("transport", "lost_hold")
    for outcome in ("success", "policy_error", "invalid_action", "policy_timeout"):
        report, cost = tracking.Diagnosis(sim.PEG).finish(outcome, {})
        assert report["first"] is None and cost["ik_calls"] == 0


def test_kit_rotation_symmetry_and_ambiguous_openings():
    grid = np.ones((2, 2), bool)
    points = np.array(
        [[x, y] for x in np.linspace(-0.0145, 0.0145, 14) for y in np.linspace(-0.0145, 0.0145, 14)]
    )
    a = (np.array([0.065, 0]), grid)
    b = (np.array([-0.065, 0]), grid)
    match = vision.kits._match(points, [a])
    assert match[-1] == 1
    assert vision.kits._match(points, [a, b]) is None


def test_require_a_stable_hook_before_wrench_and_abstain_if_it_shifts(monkeypatch):
    monitor = tracking.Diagnosis(sim.TOOLHANG)
    scene, _ = _peg()
    current = replace(scene, name="frame", staging=np.array([0, 0, 0.16]))
    monitor.track = tracking.Track(current)
    monitor.track.placed = True
    arm = np.array([[0, 0, 0.23], [0.091, 0, 0.23]])
    target = replace(scene, name="wrench")
    monkeypatch.setattr(tools, "wrench", lambda *_: target)
    monkeypatch.setattr(vision, "hook", lambda *_: arm.copy())
    for i in (0, 6):
        monitor.tick = i
        monitor._frame(None, np.eye(4))
        assert monitor.track.scene.name == "frame"
    monitor.tick = 12
    monitor._frame(None, np.eye(4))
    assert monitor.track.scene.name == "wrench"
    arm[1, 2] += 0.012
    monitor.tick = 18
    monitor._frame(None, np.eye(4))
    assert target.uncertainty == "frame_shifted"


@pytest.fixture
def placement_failure(monkeypatch):
    # The fixture runs actual isolated programs on a two-step scene. Replace
    # only the final diagnosis with a controlled placement-first failure.
    def finish(self, outcome, monitor):
        report = trial(0)["feedback"]["diagnosis"]
        if outcome == "success":
            report = {"object": "peg", "first": None, "reached": list(PHASES), "reason": "success"}
        return report, {"geometry_s": 0.01, "ik_calls": 14}

    monkeypatch.setattr(tracking.Diagnosis, "finish", finish)
    return mock_search(monkeypatch)


def test_paired_search_only_varies_permission_and_resets_each_child(tmp_path, placement_failure):
    calls, responses = placement_failure
    cfg = population.Config(sim.WARMUPS[0], 2, scenes=(7, 8), founders=1, condition="unrestricted")
    tape = tmp_path / "shared.json"
    messages = []
    for condition, allowed in zip(rules.CONDITIONS, [None, "place", "grasp"], strict=True):
        root = tmp_path / condition
        if allowed is None:
            responses.append(source())
        responses.append(change(allowed or "grasp"))
        logs.create(
            root, replace(cfg, condition=condition), founders_from=tape if allowed else None
        )
        state = engine.advance(root)
        row = state["history"][-1]
        assert row["edit"]["allowed"] == allowed
        assert row["edit"]["evidence"]["redirect"] and row["changed"] == [allowed or "grasp"]
        assert row["successes"] == (0 if allowed == "place" else 2)
        assert row["recovered"] == row["successes"] and not row["lost"]
        totals = state["summary"]
        assert totals["simulator_calls"] == totals["charged_scenes"] == 4
        assert totals["geometry_s"] == pytest.approx(0.04) and totals["ik_calls"] == 56
        assert totals["redirected"] == (1 if allowed == "grasp" else 0)
        assert totals["input_tokens"] == 20
        evaluation.verify_elite(root)
        for t, child in zip(state["history"][0]["trials"], row["trials"], strict=True):
            assert child["reset"] == t["reset"]
        body = deepcopy(calls[-1])
        common, choice = body["messages"][-1]["content"].rsplit("\n\n", 1)
        assert (f"body of {allowed}" if allowed else "any of") in choice
        body["messages"][-1]["content"] = common
        messages.append(body)
        if allowed is None:
            engine.export(root, tape)
    assert len(calls) == 4 and not responses
    assert messages[0] == messages[1] == messages[2]
    for private in (
        "geometry_s",
        "elapsed_s",
        "ik_calls",
        "private-",
        "seed",
        "milestones",
        "state_hash",
    ):
        assert private not in str(messages)
    with pytest.raises(ValueError, match="must match"):
        logs.create(tmp_path / "mismatch", replace(cfg, scenes=(1, 2)), founders_from=tape)


def test_illegal_edit_and_runtime_failure_cannot_unlock_other_functions(
    tmp_path, placement_failure
):
    calls, responses = placement_failure
    responses.extend(
        [
            source(),
            change("grasp", base=change("perceive")),
            change("place"),
            change("grasp", "return mem['missing'], False"),
            change("grasp"),
        ]
    )
    root = tmp_path / "run"
    logs.create(
        root, population.Config(sim.WARMUPS[0], 5, scenes=(0, 1), founders=1, condition="clearance")
    )
    engine.advance(root, stop_after=2)
    state = engine.advance(root)
    rows = state["history"]
    assert [r["status"] for r in rows] == ["evaluated", "invalid", "invalid", "failed", "evaluated"]
    assert rows[-1]["successes"] == 2
    assert state["summary"]["simulator_calls"] == 6 and state["summary"]["charged_scenes"] == 10
    for row in rows[1:]:
        assert row["edit"] == rows[1]["edit"] and row["edit"]["anchor"] == 1
    assert "rejected" in str(calls[2]) and "KeyError" in str(calls[-1])
    assert not (logs.folder(root, 2) / "program.py").exists()
    tape = tmp_path / "reproduce.json"
    engine.export(root, tape)
    copy = tmp_path / "copy"
    dispatch(
        parser().parse_args(["reproduce", str(tape), "--output", str(copy), "--stop-after", "3"])
    )
    dispatch(parser().parse_args(["resume", str(copy)]))
    assert len(calls) == 5
    output = tmp_path / "roundtrip.json"
    engine.export(copy, output)
    assert output.read_bytes() == tape.read_bytes()


def test_failed_geometry_does_not_redirect_without_stable_evidence():
    scene, grasp = _peg()
    scene.uncertainty = "opening_uncertain"
    obj = tracking.Track(scene)
    obj.approached = obj.lifted = obj.placed = True
    obj.last = grasp
    obj.width = 0.04
    obj.pickup_q = obj.current_q = np.zeros(9)
    report, cost = obj.result(robot.MANISKILL)
    assert report["first"] == "place" and cost == 0
    assert report["clearance"]["result"] == "opening_uncertain"
    assert tracking._moved(grasp, grasp @ pose([0.008, 0, 0]))
    assert tracking._moved(grasp, grasp @ pose([0, 0, 0], turn(np.deg2rad(6))))
    assert not tracking._moved(grasp, grasp.copy())


def test_count_both_tool_stages_but_only_one_failure_per_scene():
    batch = []
    for i, name in enumerate(("frame", "wrench")):
        row = trial(i)
        diagnosis = row["feedback"]["diagnosis"]
        diagnosis["object"] = name
        if name == "wrench":
            diagnosis["previous"] = {"object": "frame", "reached": list(PHASES)}
        batch.append(row)
    result = rules.review(batch)
    assert result["reached"]["place"] == 2
    assert result["objects"]["frame"]["reached"]["place"] == 2
    assert result["objects"]["wrench"]["reached"]["place"] == 1
    assert result["objects"]["frame"]["first_failures"]["place"] == 1


def test_joint_success_counts_both_objects_even_if_the_hook_was_occluded():
    diagnosis, cost = tracking.Diagnosis(sim.TOOLHANG).finish("success", {})
    assert cost["ik_calls"] == 0
    data = {"outcome": "success", "diagnosis": diagnosis}
    report = rules.review([{"seed": 0, "feedback": data}])
    assert report["phase"] is None and report["uncertain"] == 0
    assert report["reached"]["place"] == 1
    for item in ("frame", "wrench"):
        assert report["objects"][item]["reached"]["place"] == 1
        assert not any(report["objects"][item]["first_failures"].values())


@pytest.mark.sim
def test_physical_contrast_and_contact_audit(tmp_path):
    from contextlib import closing

    from benchmarks import repair_pilot
    from evaluator import recording

    env = repair_pilot.ContactAudit(sim.make_env(sim.PEG, False), tmp_path)
    with closing(env):
        for case in repair_pilot.CONTROLS:
            record = repair_pilot.episode(env, case, 0)
            assert record["success"] == (case == "aligned")
            finger = any("finger" in k for k in record["contacts"])
            assert finger == (case == "forward")
            if case != "aligned":
                sensor = record["diagnosis"]
                assert sensor["first"] == "place" and sensor["stable"]
                assert sensor["clearance"]["result"] == ("redirect" if finger else "not_blocked")
            path = tmp_path / f"{case}.json"
            logs.write(path, record)
            saved, metadata = recording.read(path)
            recording.replay(env, saved, metadata)
            assert record["contacts"] == env.touches


@pytest.mark.sim
@pytest.mark.parametrize("task", [sim.PEG, sim.PROCEDURAL, sim.TOOLHANG])
def test_sensor_only_fits_and_independent_reference(task):
    from contextlib import closing

    from benchmarks import repair_audit

    with closing(sim.make_env(task, False)) as env:
        raw, _ = env.reset(seed=0, options={"reconfigure": True})
        obs = sim.observe(raw, False)
        reference = repair_audit._reference(env)
        errors = repair_audit.measure(task, obs, reference)
        assert errors and max(errors.values()) < 4
        if task == sim.PROCEDURAL:
            fit = kits.estimate(obs)
            assert fit.name == "piece" and fit.goals and fit.fixture
        if task == sim.TOOLHANG:
            frame = tools.frame(obs)
            assert frame.staging is not None
            assert vision.hook(obs, frame.staging) is None
            assert tools.wrench(obs, None).uncertainty == "hook_uncertain"


def test_impossible_pinch_cannot_create_a_redirect():
    scene, grasp = _peg()
    # One alternative is off the object. The other is inside the object
    # but would drive the fingers below the supporting plane.
    scene.alternatives = ((-0.15, 0.0, 0.0), (-0.05, 0.0, -0.015))
    result, calls = clearance.assess(scene, grasp, 0.04, None, None, None)
    assert result["result"] == "no_clear_alternative" and not calls
    assert all(alt["worst_mm"] > 3 and not alt["pinch"] for alt in result["alternatives"])


def test_invalid_founder_does_not_change_second_prompt_or_charge_a_new_call(
    tmp_path, placement_failure
):
    calls, responses = placement_failure
    responses.extend(["bad", source()])
    config = population.Config(sim.WARMUPS[0], 2, scenes=(0,), condition="unrestricted")
    root = tmp_path / "a"
    logs.create(root, config)
    original = engine.advance(root)
    rows = original["history"]
    assert [r["status"] for r in rows] == ["invalid", "evaluated"]
    assert [r["operation"] for r in rows] == ["initialize", "initialize"]
    path = tmp_path / "founders.json"
    engine.export(root, path)
    root = tmp_path / "b"
    logs.create(root, replace(config, condition="phase"), founders_from=path)
    other = engine.advance(root)
    assert [engine.decision(r) for r in other["history"]] == [engine.decision(r) for r in rows]
    assert original["summary"]["live_replies"] == 2
    assert other["summary"]["live_replies"] == other["summary"]["live_input_tokens"] == 0
    assert len(calls) == 2 and other["summary"]["charged_scenes"] == 2
    assert other["summary"]["rejected"] == other["summary"]["simulator_calls"] == 1


@pytest.mark.parametrize("task", [sim.PEG, sim.PROCEDURAL, sim.TOOLHANG])
def test_new_prompt_exposes_camera_measurements_only(task):
    from evaluator.prompts import policy_prompt

    original = policy_prompt(task, phase_driver=True)
    public = policy_prompt(task, phase_driver=True, vision=True)
    assert public.startswith(original) and "robot.landmarks" in public
    for private in ("layout_hash", "state_hash", "segmentation", "get_state", "reward", "seed"):
        assert private not in public
    with pytest.raises(ValueError, match="Expected peg"):
        robot.landmarks(None, "privileged")


@pytest.mark.sim
@pytest.mark.parametrize(
    ("task", "name"),
    [
        (sim.PEG, "peg"),
        (sim.PROCEDURAL, "piece"),
        (sim.TOOLHANG, "frame"),
        (sim.TOOLHANG, "wrench"),
    ],
)
def test_robot_measurements_agree_across_isolation_boundary(task, name):
    from contextlib import closing

    from evaluator import sandbox

    body = f"""fit = robot.landmarks(obs, '{name}')
    assert fit['pose'].shape == (4, 4)
    if '{name}' == 'frame':
        assert robot.hook(obs, fit['target'][:3, 3]) is None
    if '{name}' == 'wrench':
        assert fit['ring_known']
    return np.r_[fit['pose'][:3, 3], fit['half'], robot.OPEN], True"""
    checked, _ = program.prepare(source(body))
    with closing(sim.make_env(task, False)) as env:
        frames = []
        ep = sandbox.run_candidate(env, checked, seed=0, max_steps=1, on_frame=frames.append)
    assert ep.outcome == "step_limit"
    fit = robot.landmarks(frames[0], name)
    np.testing.assert_allclose(ep.actions[0][:6], np.r_[fit["pose"][:3, 3], fit["half"]], atol=1e-6)


@pytest.mark.sim
def test_hook_measurement_on_seated_and_displaced_stand():
    """Private scoring fixtures. No generated policy runs in this test."""
    from contextlib import closing

    with closing(sim.make_env(sim.TOOLHANG, False)) as env:
        obs, _ = env.reset(seed=17, options={"reconfigure": True})
        rim = robot.landmarks(obs, "frame")["target"][:3, 3]
        assert robot.hook(obs, rim) is None
        base = env.native
        data = base.sim.data
        anchor = data.get_geom_xpos("stand_hole_vis_vis").copy()
        anchor[2] = data.get_geom_xpos("stand_base")[2] + 0.006

        def measure():
            raw = base._get_observations(force_update=True)
            return robot.hook(env._observe(raw), rim)

        observed = 0
        for angle in np.deg2rad(np.arange(0, 360, 45)):
            joint = base.frame.joints[0]
            quat = np.array([np.cos(angle / 2), 0, 0, np.sin(angle / 2)])
            origin = np.array([0.0, 0.0, 1.0])
            data.set_joint_qpos(joint, np.r_[origin, quat])
            base.sim.forward()
            offset = anchor - data.site_xpos[base.obj_site_id["frame_tip_site"]]
            data.set_joint_qpos(joint, np.r_[origin + offset, quat])
            base.sim.forward()
            assert env.milestones()["assembled"]
            arm = measure()
            if arm is not None:
                observed += 1
                true_midpoint = data.get_geom_xpos("frame_horizontal_frame") - base.table_offset
                assert np.linalg.norm(arm.mean(0) - true_midpoint) < clearance.TRANSLATION
        assert observed >= 6 and arm is not None
        # The frame stays still while the support moves away from it.
        stand = data.get_joint_qpos(base.stand.joints[0]).copy()
        stand[0] += 0.10
        data.set_joint_qpos(base.stand.joints[0], stand)
        base.sim.forward()
        assert not env.milestones()["assembled"] and measure() is None


@pytest.mark.sim
def test_held_kit_refits_translation_and_rotation_or_abstains():
    """Render a raised piece, independently perturb the expected hand pose."""
    from contextlib import closing

    import sapien
    from transforms3d.quaternions import mat2quat

    from benchmarks.audit import _pose

    with closing(sim.make_env(sim.PROCEDURAL, False)) as env:
        checked = 0
        for seed in range(13):
            raw, _ = env.reset(seed=seed, options={"reconfigure": True})
            fit = kits.estimate(sim.observe(raw, False))
            if fit is None or fit.grid is None:
                continue
            obj = env.unwrapped.obj
            correct = pose([0.04, 0.04, 0.135], turn(0.48))
            moved = correct @ np.linalg.inv(fit.pickup) @ _pose(obj)
            obj.set_pose(sapien.Pose(moved[:3, 3], mat2quat(moved[:3, :3])))
            obs = sim.observe(env.unwrapped.get_obs(), False)
            fitted = robot.track_piece(obs, correct, fit.grid)
            if fitted is not None:
                checked += 1
                assert not tracking._moved(correct, fitted)
            for slip in (pose([0.010, 0, 0]), pose([0, 0.010, 0]), pose([0, 0, 0], turn(0.25))):
                guess = correct @ slip
                measured = robot.track_piece(obs, guess, fit.grid)
                assert measured is None or tracking._moved(guess, measured)
        assert checked >= 8


@pytest.mark.sim
def test_tool_surface_support_rejects_displaced_grip():
    from contextlib import closing

    translations = [pose(axis * 0.010) for axis in np.eye(3)]
    rotations = [pose([0, 0, 0], turn(0.25, i)) for i in range(3)]
    with closing(sim.make_env(sim.TOOLHANG, False)) as env:
        for seed in range(3):
            start, _ = env.reset(seed=seed, options={"reconfigure": True})
            base = env.native
            data = base.sim.data
            for obj, fit in (
                (base.frame, tools.frame(start)),
                (base.tool, tools.wrench(start, None)),
            ):
                joint = obj.joints[0]
                original = data.get_joint_qpos(joint).copy()
                raised = original.copy()
                raised[2] += 0.100
                data.set_joint_qpos(joint, raised)
                base.sim.forward()
                obs = env._observe(base._get_observations(force_update=True))
                expected = fit.pickup.copy()
                expected[2, 3] += 0.100
                assert tools.supported(fit, obs, expected)
                for slip in translations + rotations:
                    assert not tools.supported(fit, obs, expected @ slip)
                data.set_joint_qpos(joint, original)
                base.sim.forward()


def test_physical_arrival_cannot_target_an_unexecuted_phase():
    scenes = []
    for seed in range(2):
        observer = tracking.Diagnosis(sim.PEG)
        scene, grasp = _peg()
        obj = observer.track = tracking.Track(scene)
        obj.approached = obj.lifted = obj.placed = True
        obj.last = grasp
        observer.phases = [0] * 2 + [1] * 58 + [2] * 40
        result, costs = observer.finish("truncated", {})
        assert costs["ik_calls"] == 0
        assert result["first"] == "transport" and result["reason"] == "phase_budget_exhausted"
        assert result["reached"] == list(PHASES[:-1])
        assert result["driver_steps"] == dict(zip(PHASES, (2, 58, 40, 0), strict=True))
        scenes.append({"seed": seed, "feedback": {"outcome": "truncated", "diagnosis": result}})
    evidence = rules.review(scenes)
    assert (
        rules.permission("clearance", evidence)
        == rules.permission("phase", evidence)
        == "transport"
    )


def test_action_tags_preserve_driver_order_over_cycles():
    from evaluator import protocol, sandbox
    from tests.fakes import Environment

    code, _ = program.prepare(source())
    phases = []
    ep = sandbox.run_candidate(
        Environment(), code, seed=7, physics_only=True, max_steps=9, phases=phases
    )
    assert ep.outcome == "step_limit"
    assert phases == [0, 1, 2, 3, 0, 1, 2, 3, 0]
    assert len(phases) == len(ep.actions) and protocol.RESPONSE.size == 29
    # The worker may send arbitrary bytes. An out-of-order status is never
    # accepted as evidence that the program reached placement.
    for status in (protocol.OK, protocol.PHASE_OK[2], 255):
        msg = protocol.RESPONSE.pack(status, *([0] * 7))
        invalid = f"import os\n_phase = 0\ndef act(o):\n    os.write(1, {msg!r})\n    os._exit(0)"
        phases = []
        ep = sandbox.run_candidate(
            Environment(), invalid.encode(), seed=7, physics_only=True, max_steps=2, phases=phases
        )
        assert ep.outcome == "policy_error" and not ep.actions and not phases


def test_control_ledger_reconstructs_all_permissions_and_contacts():
    from pathlib import Path

    from benchmarks import repair_pilot

    report = logs.read(Path(__file__).parents[1] / "benchmarks/repair/controls.json")
    assert set(report) == set(repair_pilot.CONTROLS)
    total = 0
    for name, run in report.items():
        rows = run["scenes"]
        assert [row["seed"] for row in rows] == list(repair_pilot.SCENES)
        assert rules.review(rows) == run["evidence"]
        assert run["successes"] == sum(row["feedback"]["outcome"] == "success" for row in rows)
        assert run["permission"] == {
            c: rules.permission(c, run["evidence"]) for c in rules.CONDITIONS
        }
        assert run["finger_first"] == sorted(
            r["seed"]
            for r in rows
            if any(
                "finger" in key and step < r["contacts"].get("peg", np.inf)
                for key, step in r["contacts"].items()
            )
        )
        assert run["permission"]["clearance"] == ("grasp" if name == "forward" else "place")
        assert run["permission"]["phase"] == "place"
        assert set(run["grasp_votes"]) == {
            r["seed"]
            for r in rows
            if r["feedback"]["diagnosis"].get("clearance", {}).get("result") == "redirect"
        }
        assert sum(r["ik_calls"] for r in rows) == (90 if name == "forward" else 0)
        mm, deg = run["held_fits"]["median_max_mm_deg"][1]
        assert mm < clearance.TRANSLATION * 1000 and deg < np.rad2deg(clearance.ANGLE)
        total += run["held_fits"]["accepted"]
    assert total == 296
    assert report["aligned"]["successes"] == 6
    fwd = report["forward"]
    assert len(set(fwd["grasp_votes"]) & set(fwd["finger_first"])) == 5


def test_paired_transcripts_share_founders_and_rebuild_prompts(tmp_path):
    """No simulator or network. Rebuild ancestry, evidence and allowed edits."""
    from pathlib import Path

    from search import monitor

    artifacts = Path(__file__).parents[1] / "benchmarks/repair"
    report = logs.read(artifacts / "comparison.json")
    first = None
    requests = {}
    for condition in rules.CONDITIONS:
        root = tmp_path / condition
        tape = logs.read(artifacts / f"{condition}.json")
        config = population.Config(**tape["config"])
        assert config.condition == condition and config.split == "development"
        assert len(tape["turns"]) == config.slots == 3
        assert tape["config"] == {**report["config"], "condition": condition}
        results = report["arms"][condition]
        founders = tape["turns"][: config.founders]
        if first is None:
            first = founders
        assert founders == first
        history = []
        for reply, metrics in zip(tape["turns"], results["slots"], strict=True):
            request = engine._request(root, config, history)
            assert logs.digest(request) == reply["request"]
            expected = reply["decision"]
            folder = logs.folder(root, request["slot"])
            folder.mkdir(parents=True)
            row, source_bytes = engine._prepare(folder, request, reply["generation"], history)
            assert row.get("policy") == expected["policy"]
            if source_bytes:
                row["status"] = "evaluated"
                row["behavior"] = expected["behavior"]
                row["trials"] = [
                    {"seed": seed, "feedback": feedback, "ik_calls": count}
                    for seed, feedback, count in zip(
                        config.scenes, expected["trials"], expected["ik_calls"], strict=True
                    )
                ]
                row["progress"] = sum(monitor.progress(f) for f in expected["trials"])
                assert rules.review(row["trials"]) == metrics["evidence"]
                assert all(
                    sum(f["diagnosis"]["driver_steps"].values()) == f["steps"]
                    for f in expected["trials"]
                )
                assert not any(f["outcome"] == "success" for f in expected["trials"])
                if "edit" in row:
                    row.update(recovered=0, lost=0)
            else:
                assert condition == "phase" and row["status"] == "invalid"
            assert engine.decision(row) == expected
            history.append(row)
        requests[condition] = request
        assert population.archive(history, config.elite_size) == results["elites"]
        assert sum(len(row["trials"]) for row in history) == results["simulator_calls"]
        assert sum(r["usage"]["input"] for r in history) == results["input_tokens"]
        assert sum(r["usage"]["output"] for r in history) == results["output_tokens"]
    assert requests["phase"] == requests["clearance"]
    assert requests["clearance"]["edit"]["allowed"] == "transport"
    assert requests["unrestricted"]["edit"]["allowed"] is None
    for request in requests.values():
        message = request["body"]["messages"][-1]
        message["content"] = message["content"].rsplit("\n\n", 1)[0]
        request["edit"].pop("allowed")
    assert requests["unrestricted"] == requests["clearance"]


@pytest.mark.parametrize("before,at_release", [(True, True), (True, False), (False, True)])
def test_release_with_incomplete_pose_never_votes_for_clearance(monkeypatch, before, at_release):
    scene, grasp = _peg()
    obj = tracking.Track(scene)
    obj.grip = obj.last = obj.reference = grasp
    obj.approached = obj.lifted = True
    obj.accepted = 3
    obj.travel = 0.10
    obj.width = 0.04
    obj.last_tick = 40
    obs = SimpleNamespace(qpos=np.r_[np.zeros(7), 0.020, 0.020])
    hand = scene.goals[0] @ grasp
    monkeypatch.setattr(vision, "track_peg", lambda *_: None)
    monkeypatch.setattr(vision.peg, "rear", lambda *_: None)
    visible = iter([before, at_release])
    monkeypatch.setattr(tracking.peg, "tip_visible", lambda *_: next(visible))
    obj.observe(45, obs, hand)
    obs.qpos[-2:] = 0.035
    obj.observe(46, obs, hand)
    report, calls = obj.result(None)
    assert calls == 0
    if before and at_release:
        assert report["first"] == "place" and report["reason"] == "tip_visible_at_release"
        assert not report["stable"] and report["clearance"]["result"] == "occluded"
        assert "target_delta_mm" not in report
    else:
        assert report["first"] is None and report["reason"] == "release_after_occlusion"
