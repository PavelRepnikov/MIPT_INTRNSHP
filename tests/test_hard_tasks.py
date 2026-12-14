"""Integration checks. Controlled scoring fixtures never enter the pilot."""

from contextlib import closing

import numpy as np
import pytest

from benchmarks import audit
from evaluator import protocol, recording, robot, sandbox
from evaluator import simulator as sim
from evaluator.policy import hold
from evaluator.rollout import run_episode

pytestmark = pytest.mark.sim


@pytest.mark.parametrize("task", audit.TASKS)
def test_camera_support_layout_diversity_and_calibration(task):
    report = audit.audit(task, [17, 23])
    assert report["layouts"] == 2
    if task == sim.TOOLHANG:
        assert report["distinct_object_poses"] == {"stand": 1, "frame": 2, "wrench": 2}
    else:
        assert report["geometry"] == 2
    assert report["max_fk_element_error"] < 1e-5
    assert report["max_local_ik_error_mm"] < 1.0
    assert all(probe["either"] == 2 for probe in report["depth_support"].values())


@pytest.mark.parametrize("task", (*audit.TASKS, sim.ASSEMBLY))
def test_worker_motion_and_replay(task, tmp_path):
    import imageio_ffmpeg

    source = b"""
target = None
t = 0
def act(obs):
    global target, t
    assert set(vars(obs)) == {"qpos", "qvel", "cameras"}
    assert tuple(obs.cameras) == ("base_camera", "hand_camera")
    if target is None:
        pose = robot.fk(obs.qpos)
        c, s = np.cos(0.08), np.sin(0.08)
        rotation = np.array([[c,-s,0],[s,c,0],[0,0,1]]) @ pose[:3,:3]
        target = (pose[:3,3] + [0.02,0.01,-0.025], rotation)
    t += 1
    return robot.move(obs.qpos, *target, grip=robot.CLOSE if t <= 9 else robot.OPEN)
"""
    profile = robot.OSC if task in sim.OSC_TASKS else robot.MANISKILL
    with closing(sim.make_env(task, False)) as env:
        poses, widths, wrists = [], [], []

        def capture(obs):
            poses.append(profile.fk(obs.qpos))
            widths.append(sum(obs.qpos[-2:]))
            wrists.append(obs.cameras["hand_camera"].extrinsic_cv)
            for view in obs.cameras.values():
                assert view.depth_m.max() > 0 and np.ptp(view.rgb) > 0

        episode = sandbox.run_candidate(env, source, seed=17, max_steps=24, on_frame=capture)
        assert episode.outcome == "step_limit"
        assert not np.array_equal(wrists[0], wrists[-1])
        assert widths[9] < min(widths[0], widths[-1])
        delta = poses[-1][:3, 3] - poses[0][:3, 3]
        np.testing.assert_allclose(delta, [0.02, 0.01, -0.025], atol=0.002)
        rotation = poses[-1][:3, :3] @ poses[0][:3, :3].T
        assert np.arctan2(rotation[1, 0], rotation[0, 0]) == pytest.approx(0.08, abs=0.005)
        other = run_episode(env, hold, seed=23, max_steps=1)
        assert other.layout_hash != episode.layout_hash
        path = tmp_path / "replay.mp4"
        recording.replay(env, episode, sim.metadata(env, False), path)
        assert imageio_ffmpeg.count_frames_and_secs(str(path))[0] == 25


def test_toolhang_cameras_after_switching_renderers():
    # Run headless in CI to exercise the shared EGL display. Do not rely on
    # other simulation tests having run in a particular order.
    def trial(task):
        with closing(sim.make_env(task, False)) as env:
            return run_episode(env, hold, seed=17, max_steps=2)

    before = trial(sim.TOOLHANG)
    trial(sim.PEG)
    after = trial(sim.TOOLHANG)
    assert before.reset_sensor_hash == after.reset_sensor_hash
    assert before.state_hashes == after.state_hashes


def test_toolhang_frozen_reset_is_byte_stable():
    # Seed 17 exposed 1-level differences in wrist RGB with MuJoCo's default
    # multisampling, even when no action or physics step separated the renders.
    with closing(sim.make_env(sim.TOOLHANG, False)) as env:
        obs, _ = env.reset(seed=17, options={"reconfigure": True})
        frame = protocol.encode(obs, False)
        state = sim.state_hash(env)
        assert env.native.sim._render_context_offscreen.con.offSamples == 0
        assert sim.metadata(env, False)["settings"]["offsamples"] == 0
        for _ in range(32):
            raw = env.native._get_observations(force_update=True)
            assert protocol.encode(env._observe(raw), False) == frame
        assert sim.state_hash(env) == state


def test_peg_size_offset_hash_and_native_scorer():
    with closing(sim.make_env(sim.PEG, True)) as env:
        env.reset(seed=17, options={"reconfigure": True})
        base = env.unwrapped
        digest = sim.layout_hash(env)
        base.peg_half_sizes[0, 1] += 0.001
        assert digest != sim.layout_hash(env)
        env.reset(seed=17, options={"reconfigure": True})
        assert digest == sim.layout_hash(env)
        base.box_hole_offsets.raw_pose[0, 1] += 0.001
        assert digest != sim.layout_hash(env)
        env.reset(seed=17, options={"reconfigure": True})
        assert not base.evaluate()["success"].item()
        base.peg.set_pose(base.goal_pose)
        _, _, term, trunc, info = env.step(hold(None))
        assert term.item() and not trunc.item() and info["success"].item()
        assert sim.milestones(env, info)["entered"]


def test_kit_catalog_and_collision_fit_for_every_piece():
    import sapien
    from transforms3d.euler import euler2quat

    from evaluator import kits

    shapes = [kits.footprint(i) for i in range(len(kits.SHAPES))]
    assert len(shapes) == 20
    for i, shape in enumerate(shapes):
        for other in shapes[:i]:
            assert all(not np.array_equal(shape, np.rot90(other, k)) for k in range(4))
    # Drop each piece into its corresponding hole, without a robot policy.
    catalog = kits.catalog()
    seeds = {}
    for seed in range(128):
        kit_id = np.random.RandomState(seed).randint(kits.KIT_COUNT)
        seeds.setdefault(catalog[kit_id]["obj_to_place"], (seed, kit_id))
    assert len(seeds) == 20
    with closing(sim.make_env(sim.PROCEDURAL, True)) as env:
        for piece, (seed, kit_id) in seeds.items():
            env.reset(seed=seed, options={"reconfigure": True})
            base = env.unwrapped
            assert base.kit_id == kit_id and base.object_ids.item() == piece
            assert not base.evaluate()["success"].item()
            point = sim.array(base.goal_pos)[0].copy()
            angle = base.goal_rot.item()
            # A half-period turn is incorrect even with exact position.
            wrong = angle + kits.period(piece) / 2
            base.obj.set_pose(sapien.Pose(point, euler2quat(0, 0, wrong)))
            assert not base.evaluate()["rot_correct"].item()
            point[2] = 0.030
            base.obj.set_pose(sapien.Pose(point, euler2quat(0, 0, angle + kits.period(piece))))
            for _ in range(8):
                _, _, term, _, info = env.step(hold(None))
                if term.item():
                    break
            assert info["success"].item(), (piece, info)
            assert sim.milestones(env, info)["aligned"]


def test_toolhang_native_stages_require_joint_success():
    with closing(sim.make_env(sim.TOOLHANG, True)) as env:
        env.reset(seed=17, options={"reconfigure": True})
        base = env.native
        data = base.sim.data

        def align(obj, quat, site, target):
            origin = np.array([0.0, 0.0, 1.0])
            data.set_joint_qpos(obj.joints[0], np.r_[origin, quat])
            base.sim.forward()
            offset = target - data.site_xpos[base.obj_site_id[site]]
            data.set_joint_qpos(obj.joints[0], np.r_[origin + offset, quat])
            base.sim.forward()

        hole = data.get_geom_xpos("stand_hole_vis_vis").copy()
        hole[2] = data.get_geom_xpos("stand_base")[2] + 0.006
        align(base.frame, [0, 0, 0, 1], "frame_tip_site", hole)
        assert env.milestones()["assembled"] and not base._check_success()
        hook = data.get_geom_xpos("frame_horizontal_frame").copy()
        q = np.sqrt(0.5)
        align(base.tool, [q, 0, q, 0], "tool_hole1_center", hook + [0.01, 0, -0.006])
        _, _, term, trunc, info = env.step(hold(None))
        assert term and not trunc and info["success"] and env.milestones()["hanging"]
        # Displace the stand without changing either hanging object.
        stand = data.get_joint_qpos(base.stand.joints[0]).copy()
        stand[0] += 0.1
        data.set_joint_qpos(base.stand.joints[0], stand)
        base.sim.forward()
        flags = env.milestones()
        assert flags["hanging"] and not flags["assembled"] and not base._check_success()


@pytest.mark.parametrize("task", sim.OSC_TASKS)
def test_osc_native_timeout_and_exact_replay(task):
    with closing(sim.make_env(task, True)) as env:
        ep = run_episode(env, hold, seed=23, physics_only=True)
        assert len(ep.actions) == 1000
        assert ep.truncated and not ep.terminated and ep.outcome == "truncated"
        recording.replay(env, ep, sim.metadata(env, True))


def test_grouped_kit_splits_and_no_official_asset_fallback(tmp_path, monkeypatch):
    import json
    from collections import Counter

    import mani_skill

    from benchmarks import splits
    from evaluator.kits import KIT_COUNT, SHAPES, catalog, layout

    manifest = splits.build()
    assert manifest == json.loads(splits.MANIFEST.read_text())
    reserved = {splits.kit_for_seed(seed, KIT_COUNT) for seed in range(splits.DEVELOPMENT_END)}
    episodes = catalog()
    # Distinct board numbers must also correspond to different sockets.
    # Check the ordered shapes alone so a symmetry-equivalent turn never counts.
    assert len({tuple(layout(kit)) for kit in range(KIT_COUNT)}) == KIT_COUNT
    for phase, seeds in manifest["scenes"][sim.PROCEDURAL].items():
        ids = {splits.kit_for_seed(seed, KIT_COUNT) for seed in seeds}
        assert len(ids) == len(seeds) and not reserved.intersection(ids)
        reserved.update(ids)
        targets = Counter(episodes[kit]["obj_to_place"] for kit in ids)
        assert len(targets) == min(len(seeds), len(SHAPES))
        if phase != "search":
            assert len(set(targets.values())) == 1

    monkeypatch.setattr(mani_skill, "ASSET_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="Missing AssemblingKits"):
        sim.make_env(sim.KITS, True)


def test_real_peg_grasp_from_an_untouched_reset():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "examples/lift_peg.py").read_bytes()
    with closing(sim.make_env(sim.PEG, False)) as env:
        ep = sandbox.run_candidate(env, source, seed=17, max_steps=46)
        assert not ep.success and ep.outcome == "step_limit"
        assert ep.milestones["near"] <= ep.milestones["grasped"] < ep.milestones["lifted"]
        recording.replay(env, ep, sim.metadata(env, False))
