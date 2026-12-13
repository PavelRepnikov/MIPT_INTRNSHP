"""Calibrate public fits against private references on development resets only."""

import argparse
from contextlib import closing
from pathlib import Path

import numpy as np

from evaluator import simulator as sim
from search import logs
from search.repair import kits, peg, tools

from .audit import _pose

COUNTS = {sim.PEG: 64, sim.PROCEDURAL: 64, sim.TOOLHANG: 12}


def _reference(env):
    task = env.spec.id
    base = env.unwrapped
    if task == sim.PEG:
        return {
            "pickup": _pose(base.peg),
            "goal": sim.array(base.goal_pose.to_transformation_matrix())[0],
        }
    if task == sim.PROCEDURAL:
        from evaluator.kits import period

        return {
            "pickup": _pose(base.obj),
            "goal": sim.array(base.goal_pos)[0],
            "angle": base.goal_rot.item(),
            "period": period(base.object_ids.item()),
        }
    suite = base.native
    data = suite.sim.data
    return {
        "frame": data.get_geom_xpos("frame_grip_frame") - suite.table_offset,
        "wrench": data.get_geom_xpos("tool_grip_g0_vis") - suite.table_offset,
        "tip": data.site_xpos[suite.obj_site_id["frame_tip_site"]] - suite.table_offset,
        "ring": data.site_xpos[suite.obj_site_id["tool_hole1_center"]] - suite.table_offset,
        "stand": data.get_geom_xpos("stand_hole_vis_vis") - suite.table_offset,
    }


def _mm(delta):
    return float(1000 * np.linalg.norm(delta))


def _angle(axis, reference):
    dot = axis @ reference / np.linalg.norm(reference)
    return float(np.degrees(np.arccos(np.clip(dot, -1, 1))))


def measure(task, obs, truth):
    if task == sim.TOOLHANG:
        frame = tools.frame(obs)
        wrench = tools.wrench(obs, None)
        if (
            not frame
            or frame.staging is None
            or not wrench
            or wrench.uncertainty != "hook_uncertain"
        ):
            return None
        row = {"stand_mm": _mm(frame.staging - truth["stand"])}
        for fit, feature in ((frame, "tip"), (wrench, "ring")):
            grip = truth[fit.name]
            row[fit.name + "_mm"] = _mm(fit.pickup[:3, 3] - grip)
            row[fit.name + "_deg"] = _angle(fit.pickup[:3, 0], truth[feature] - grip)
        return row
    if task == sim.PEG:
        fit = peg.estimate(obs)
        if not fit or not fit.goals:
            return None
        row = {}
        for name, value in (("pickup", fit.pickup), ("goal", fit.goals[0])):
            row[name + "_mm"] = _mm(value[:3, 3] - truth[name][:3, 3])
            row[name + "_deg"] = _angle(value[:3, 0], truth[name][:3, 0])
        return row
    fit = kits.estimate(obs)
    if not fit or not fit.goals:
        return None
    rotation = truth["pickup"][:3, :3].T @ fit.pickup[:3, :3]
    period = truth["period"]
    delta = np.arctan2(rotation[1, 0], rotation[0, 0]) + truth["angle"]
    return {
        "pickup_xy_mm": _mm(fit.pickup[:2, 3] - truth["pickup"][:2, 3]),
        "recess_xy_mm": _mm(fit.staging[:2] - truth["goal"][:2]),
        "yaw_deg": float(np.degrees(abs((delta + period / 2) % period - period / 2))),
    }


def summarize(rows):
    accepted = [r for r in rows if r]
    if not accepted:
        raise ValueError("No complete pose estimates")
    return {
        "accepted": len(accepted),
        "resets": len(rows),
        "abstained_seeds": [i for i, row in enumerate(rows) if row is None],
        "median_max": {
            k: [round(float(v), 3) for v in np.percentile([r[k] for r in accepted], [50, 100])]
            for k in accepted[0]
        },
    }


def calibrate(task):
    rows = []
    with closing(sim.make_env(task, False)) as env:
        for i in range(COUNTS[task]):
            raw, _ = env.reset(seed=i, options={"reconfigure": True})
            rows.append(measure(task, sim.observe(raw, False), _reference(env)))
    return summarize(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=COUNTS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("Choose a fresh output file")
    results = {}
    for task in [args.task] if args.task else COUNTS:
        results[task] = calibrate(task)
        print(task, results[task], flush=True)
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        logs.write(args.output, results)
    if args.reference:
        expected = logs.read(args.reference)
        if any(result != expected[task] for task, result in results.items()):
            raise ValueError("Calibration changed on this installation")


if __name__ == "__main__":
    main()
