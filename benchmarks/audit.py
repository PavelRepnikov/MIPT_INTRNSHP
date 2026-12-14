"""Offline geometry audit. Only the evaluator can see the reference poses."""

import json
from itertools import product

import numpy as np

from evaluator import robot
from evaluator import simulator as sim

DEVELOPMENT = (0, 1, 2, 3, 4, 5, 6, 7, 17, 23, 42, 43)
TASKS = (sim.PEG, sim.PROCEDURAL, sim.TOOLHANG)


def _depth_error(camera, points):
    """Observed minus expected optical depth at each table-frame reference."""
    points = np.atleast_2d(points)
    xyz = points @ camera.extrinsic_cv[:, :3].T + camera.extrinsic_cv[:, 3]
    pixels = xyz @ camera.intrinsic_cv.T
    u, v = np.floor(pixels[:, :2] / pixels[:, 2:]).astype(int).T
    h, w = camera.depth_m.shape
    valid = (xyz[:, 2] > 0) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
    observed = np.full(len(points), np.nan)
    observed[valid] = camera.depth_m[v[valid], u[valid]]
    observed[observed <= 0] = np.nan
    return observed - xyz[:, 2]


def _pose(actor):
    return sim.array(actor.pose.to_transformation_matrix())[0]


def _apply(pose, points):
    return np.array(points) @ pose[:3, :3].T + pose[:3, 3]


def _peg(base, camera):
    length, radius, _ = sim.array(base.peg_half_sizes)[0]
    # Sample both colors and the opening plane. Rays through an opening must
    # return a surface behind it. Points in front are occluders.
    metrics = {}
    for sign, name in ((1, "orange"), (-1, "white")):
        points = list(
            product(
                sign * length * np.array([0.2, 0.5, 0.8]),
                radius * np.array([-0.5, 0, 0.5]),
                [radius],
            )
        )
        error = _depth_error(camera, _apply(_pose(base.peg), points))
        metrics[name] = np.sum(abs(error) < 0.005) >= 3
    offsets = radius * np.array([-0.5, 0, 0.5])
    mouth = list(product([-length], offsets, offsets))
    pose = sim.array(base.box_hole_pose.to_transformation_matrix())[0]
    metrics["opening"] = np.sum(_depth_error(camera, _apply(pose, mouth)) > 0.005) >= 3
    return metrics


def _kit(base, camera):
    from evaluator.kits import CELL, THICKNESS, footprint

    mask = footprint(base.object_ids.item())
    i, j = np.nonzero(mask)
    centers = np.column_stack((j + 0.5 - mask.shape[1] / 2, mask.shape[0] / 2 - i - 0.5))
    points = np.column_stack((centers * CELL, np.full(len(i), THICKNESS)))
    loose = _apply(_pose(base.obj), points)
    orientation = robot._yaw(base.goal_rot.item())
    target = points @ orientation.T + sim.array(base.goal_pos)[0]
    return {
        "piece": np.sum(abs(_depth_error(camera, loose)) < 0.005) >= 3,
        "recess": np.sum(_depth_error(camera, target) > 0.005) >= 2,
    }


def _tool(env, camera):
    # Test evidence near actual geometry, including the stand's *offset* socket.
    data = env.sim.data
    points = robot.point_cloud(camera) + env.table_offset
    anchors = {
        "frame_grip": (data.get_geom_xpos("frame_grip_frame"), 0.025),
        "socket": (data.get_geom_xpos("stand_hole_vis_vis"), 0.009),
        "ring": (data.site_xpos[env.obj_site_id["tool_hole1_center"]], 0.019),
    }
    return {
        key: np.count_nonzero(((points - center) ** 2).sum(axis=1) < radius**2) >= 3
        for key, (center, radius) in anchors.items()
    }


def reference_pose(env):
    if env.spec.id not in sim.OSC_TASKS:
        return _pose(env.unwrapped.agent.tcp)
    base = env.native
    site = base.robots[0].eef_site_id["right"]
    pose = np.eye(4)
    pose[:3, :3] = base.sim.data.site_xmat[site].reshape(3, 3)
    pose[:3, 3] = base.sim.data.site_xpos[site] - base.table_offset
    return pose


def audit(task, seeds=DEVELOPMENT):
    env = sim.make_env(task, physics_only=False)
    profile = robot.TOOLHANG if task == sim.TOOLHANG else robot.MANISKILL
    probe = {sim.PEG: _peg, sim.PROCEDURAL: _kit, sim.TOOLHANG: _tool}[task]
    errors, ik_errors, layouts, catalog = [], [], set(), set()
    poses = {}
    counts = {}
    try:
        for seed in seeds:
            raw, _ = env.reset(seed=seed, options={"reconfigure": True})
            obs = sim.observe(raw, False)
            layouts.add(sim.layout_hash(env))
            if task == sim.PROCEDURAL:
                catalog.add(env.unwrapped.kit_id)
            elif task == sim.PEG:
                catalog.add(tuple(sim.array(env.unwrapped.peg_half_sizes).ravel()))
            elif task == sim.TOOLHANG:
                # Count each object separately. A varied frame alone could
                # otherwise hide a wrench that never moves between seeds.
                for name, pose in zip(("stand", "frame", "wrench"), env.layout(), strict=True):
                    poses.setdefault(name, set()).add(tuple(pose))
            pose = profile.fk(obs.qpos)
            errors.append(np.max(np.abs(pose - reference_pose(env))))
            goal = pose[:3, 3] + [0.02, 0.01, -0.025]
            q = profile.ik(obs.qpos, goal)
            if q is None:
                raise RuntimeError(f"Local IK failed for {task} on development reset {seed}")
            ik_errors.append(np.linalg.norm(profile.fk(q)[:3, 3] - goal))
            base = env.native if task == sim.TOOLHANG else env.unwrapped
            views = [probe(base, camera) for camera in obs.cameras.values()]
            for key in views[0]:
                tally = counts.setdefault(key, {"base": 0, "either": 0})
                tally["base"] += int(views[0][key])
                tally["either"] += int(any(view[key] for view in views))
    finally:
        env.close()
    return {
        "resets": len(seeds),
        "layouts": len(layouts),
        "geometry": len(catalog) or None,
        "distinct_object_poses": {name: len(values) for name, values in poses.items()},
        "max_fk_element_error": float(max(errors)),
        "max_local_ik_error_mm": float(1000 * max(ik_errors)),
        "depth_support": counts,
    }


if __name__ == "__main__":
    for task in TASKS:
        print(task, json.dumps(audit(task)), flush=True)
