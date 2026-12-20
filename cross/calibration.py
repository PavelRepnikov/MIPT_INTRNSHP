"""Verify the relationship between the TCP frame and the physical fingers.

Only a development diagnostic uses simulator pad positions. Programs receive
the fixed mount convention and the existing public sensors.
"""

import argparse
from pathlib import Path

import numpy as np

from evaluator import robot
from evaluator import simulator as sim
from search import logs

from .program import MODES, PARTS, TASKS, check

FILE = Path(__file__).with_suffix(".json")
SEEDS = (0, 1, 17)


def tcp_axis(tcp, pads):
    span = (np.asarray(pads)[0] - pads[1]) @ tcp[:3, :3]
    scale = np.linalg.norm(span)
    check(scale > 0.01, "open fingers")
    return np.abs(span / scale)


def pads(env, mode):
    if mode == "panda":
        return [
            sim.array(link.pose.p)[0]
            for link in env.unwrapped.agent.robot.get_links()
            if "finger" in link.name
        ]
    robot_env = env.native
    model = robot_env.sim.model
    return [
        robot_env.sim.data.geom_xpos[i] - robot_env.table_offset
        for i in range(model.ngeom)
        if (model.geom_id2name(i) or "").endswith("pad_collision")
    ]


def measure(key):
    mode = MODES[key]
    arm = robot.MANISKILL if mode == "panda" else robot.OSC
    env = sim.make_env(TASKS[key], False)
    rows = []
    try:
        for seed in SEEDS:
            raw, _ = env.reset(seed=seed, options={"reconfigure": True})
            obs = sim.observe(raw, False)
            contacts = pads(env, mode)
            check(len(contacts) == 2, "two finger references")
            tcp = arm.fk(obs.qpos)
            axis = tcp_axis(tcp, contacts)
            mid = (np.mean(contacts, axis=0) - tcp[:3, 3]) @ tcp[:3, :3]
            levels = []
            for t in range(7):
                if t:
                    raw, *_ = env.step(arm.gripper(arm.OPEN))
                    obs = sim.observe(raw, False)
                if t in (0, 6):
                    lm = arm.landmarks(obs, PARTS[key][0])
                    levels.append(None if lm is None else round(float(lm["pose"][2, 3]) * 1000, 3))
            rows.append(
                {
                    "seed": seed,
                    "unit_axis": np.round(axis, 6).tolist(),
                    "midpoint_mm": np.round(1000 * mid, 3).tolist(),
                    "camera_z_mm": levels,
                }
            )
    finally:
        env.close()
    validate(key, rows)
    return rows


def validate(key, rows):
    check([row["seed"] for row in rows] == list(SEEDS), "calibration seeds")
    mode = MODES[key]
    for row in rows:
        expected = [0, 1, 0] if mode == "panda" else [1, 0, 0]
        check(np.allclose(row["unit_axis"], expected, rtol=0, atol=0.00001), "TCP closing axis")
        check(
            abs(row["midpoint_mm"][2] - (-45 if mode == "panda" else -3.6)) < 0.05,
            "finger reference",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(TASKS))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = args.out or FILE
    if args.verify and not args.task:
        saved = logs.read(path)
        check(set(saved) == set(TASKS), "complete calibration")
        for k, r in saved.items():
            validate(k, r)
        print("Checked three seeds per task")
        return
    if args.task is None:
        parser.error("run one simulator at a time with --task")
    rows = measure(args.task)
    if args.verify:
        check(logs.read(path)[args.task] == rows, "calibration replay")
    else:
        saved = logs.read(path) if path.exists() else {}
        check(args.task not in saved, "new calibration")
        logs.write(path, {**saved, args.task: rows})
    print(args.task, rows)


if __name__ == "__main__":
    main()
