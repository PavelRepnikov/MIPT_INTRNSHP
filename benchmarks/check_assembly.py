"""Audit D2 geometry on development resets. Only this evaluator sees reference poses."""

import json
from contextlib import closing

import numpy as np

from evaluator import robot
from evaluator import simulator as sim

from .audit import reference_pose


def errors(measured, reference, period):
    delta = np.linalg.norm(measured[:3, 3] - reference[:3])
    yaw = np.arctan2(measured[1, 0], measured[0, 0])
    truth = 2 * np.arctan2(reference[6], reference[3])
    angle = abs((yaw - truth + period / 2) % period - period / 2)
    return 1000 * delta, np.rad2deg(angle)


def audit():
    names = ("base", "insert", "cap")
    poses = {name: set() for name in names}
    rows = {name: {"center_mm": [], "yaw_deg": []} for name in names}
    missing = {}
    fk, ik = [], []
    with closing(sim.make_env(sim.ASSEMBLY, False)) as env:
        for seed in range(32):
            obs, _ = env.reset(seed=seed, options={})
            pose = robot.OSC.fk(obs.qpos)
            fk.append(float(abs(pose - reference_pose(env)).max()))
            goal = pose[:3, 3] + [0.02, 0.01, -0.025]
            q = robot.OSC.ik(obs.qpos, goal)
            if q is None:
                raise RuntimeError(f"Local IK failed for seed {seed}")
            ik.append(1000 * np.linalg.norm(robot.OSC.fk(q)[:3, 3] - goal))
            # Fix the predictions before accessing the reference.
            first, cap = (robot.landmarks(obs, part) for part in names[1:])
            truth = env.layout()
            truth[:, :3] -= env.native.table_offset
            fits = (first or cap, first, cap)
            for i, name in enumerate(names):
                poses[name].add(tuple(truth[i]))
                measured = fits[i] and fits[i]["pose" if i else "target"]
                if measured is None:
                    missing.setdefault(name, []).append(seed)
                    continue
                distance, yaw = errors(measured, truth[i], np.pi if i else np.pi / 2)
                rows[name]["center_mm"].append(distance)
                if i and not fits[i]["axis_known"]:
                    missing.setdefault(name + "_axis", []).append(seed)
                else:
                    rows[name]["yaw_deg"].append(yaw)
    return {
        "development": [0, 31],
        "distinct_poses": {name: len(values) for name, values in poses.items()},
        "max_fk_element_error": max(fk),
        "max_local_ik_error_mm": max(ik),
        "abstentions": missing,
        "fits": {
            name: {
                k: {"count": len(v), "median": np.median(v), "max": max(v)}
                for k, v in values.items()
            }
            for name, values in rows.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, allow_nan=False))
