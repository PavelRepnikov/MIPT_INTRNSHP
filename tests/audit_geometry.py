"""Offline calibration check. Only aggregate errors leave this test process."""

import numpy as np

from evaluator import robot, simulator


def estimate(camera, channel):
    rgb = camera.rgb.astype(float)
    color = rgb[:, :, channel]
    other = np.delete(rgb, channel, axis=2).max(axis=2)
    mask = (color > 80) & (color > 1.6 * other)
    return robot.box_pose(camera, mask, [0.04] * 3)


def audit(task, seeds):
    env = simulator.make_env(task, physics_only=False)
    centers, yaws = [], []
    attempted = used_wrist = 0
    try:
        for seed in seeds:
            raw, _ = env.reset(seed=seed, options={"reconfigure": True})
            cameras = simulator.observe(raw, False).cameras
            cubes = [env.unwrapped.cubeA, env.unwrapped.cubeB]
            if task == "StackPyramid-v1":
                cubes.append(env.unwrapped.cubeC)
            for channel, cube in enumerate(cubes):
                attempted += 1
                pose = estimate(cameras["base_camera"], channel)
                if pose is None:
                    used_wrist += 1
                    pose = estimate(cameras["hand_camera"], channel)
                    if pose is None:
                        continue
                actual = simulator.array(cube.pose.to_transformation_matrix())[0]
                centers.append(1000 * np.linalg.norm(actual[:3, 3] - pose[:3, 3]))
                alignment = np.abs(actual[:2, :2].T @ pose[:2, 0])
                yaws.append(np.rad2deg(np.arccos(np.clip(alignment.max(), 0, 1))))
    finally:
        env.close()
    print(f"{task}  estimated {len(centers)}/{attempted}  tried wrist {used_wrist} times")
    if centers:
        for label, errors in (("center mm", centers), ("yaw degrees", yaws)):
            median, p90, worst = np.percentile(errors, [50, 90, 100])
            print(f"  {label}  median {median:.2f}  p90 {p90:.2f}  max {worst:.2f}")


if __name__ == "__main__":
    for task in simulator.HORIZONS:
        audit(task, range(16))
