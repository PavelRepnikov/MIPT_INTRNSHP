# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#     "robosuite==1.5.2",
#     "mujoco==3.3.7",
#     "numpy==1.26.4",
#     "h5py==3.16.0",
# ]
# ///
"""Offline feasibility check for ToolHang. No worker, generated code or search."""

import os
import time

os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("PYOPENGL_PLATFORM", "egl")

import numpy as np
import robosuite as suite
from robosuite import macros
from robosuite.utils.camera_utils import (
    get_camera_extrinsic_matrix,
    get_camera_intrinsic_matrix,
    get_real_depth_map,
)

CAMERAS = ("agentview", "robot0_eye_in_hand")
SIZE = 256
HORIZON = 1000


def check_sensors(env, obs):
    for kind in ("pos", "vel"):
        arm, fingers = obs[f"robot0_joint_{kind}"], obs[f"robot0_gripper_q{kind}"]
        assert arm.shape == (7,) and fingers.shape == (2,)
        assert np.isfinite(np.concatenate([arm, fingers])).all()
    for camera in CAMERAS:
        rgb = obs[f"{camera}_image"]
        raw = obs[f"{camera}_depth"]
        if not (raw.min() >= 0 and raw.max() <= 1):
            raise ValueError(
                f"{camera} returned depth outside [0, 1] at step {env.timestep} "
                f"(min={raw.min()}, max={raw.max()})"
            )
        depth = get_real_depth_map(env.sim, raw)
        intrinsics = get_camera_intrinsic_matrix(env.sim, camera, SIZE, SIZE)
        extrinsics = get_camera_extrinsic_matrix(env.sim, camera)
        assert rgb.shape == (SIZE, SIZE, 3) and rgb.dtype == np.uint8 and np.ptp(rgb) > 0
        assert depth.shape == (SIZE, SIZE, 1) and np.isfinite(depth).all()
        assert depth.min() > 0 and np.ptp(depth) > 0
        assert intrinsics.shape == (3, 3) and intrinsics[0, 0] > 0
        assert extrinsics.shape == (4, 4) and np.isfinite(extrinsics).all()


def exercise(seed, steps=16):
    env = suite.make(
        "ToolHang",
        robots="Panda",
        seed=seed,
        horizon=HORIZON,
        control_freq=20,
        has_renderer=False,
        has_offscreen_renderer=True,
        # Each seed gets a new environment. Reuse its EGL context on reset.
        hard_reset=False,
        use_object_obs=False,
        use_camera_obs=True,
        camera_names=CAMERAS,
        camera_depths=True,
        camera_heights=SIZE,
        camera_widths=SIZE,
        camera_segmentations=None,
    )
    try:
        obs = env.reset()
        check_sensors(env, obs)
        initial = {camera: obs[f"{camera}_depth"].copy() for camera in CAMERAS}
        assert env.action_dim == 7 and env.robots[0].part_controllers["right"].name == "OSC_POSE"
        assert "object-state" not in obs and not env._check_success()
        # Compare actual placements separately from robot noise. All privileged
        # arrays stay in this offline check and are never passed to a policy.
        ids = [env.obj_body_id[name] for name in ("frame", "tool")]
        data = env.sim.data
        layout = np.hstack((data.body_xpos[ids], data.body_xquat[ids]))
        trajectory = [np.concatenate((data.qpos, data.qvel))]
        widths = []
        started = time.perf_counter()
        for step in range(1, steps + 1):
            grip = 1 if step <= 8 else -1
            obs, reward, done, _ = env.step(np.array([0, 0, 0, 0, 0, 0, grip], dtype=float))
            check_sensors(env, obs)
            assert done == (step == HORIZON)
            assert reward == 0 and not env._check_success()
            trajectory.append(np.concatenate((data.qpos, data.qvel)))
            if step in (8, 16):
                widths.append(np.ptp(obs["robot0_gripper_qpos"]))
        print(
            f"Seed {seed} completed {steps} control steps in {time.perf_counter() - started:.2f}s"
        )
        assert widths[0] < widths[1], "Expected positive to close and negative to open"
        for camera in CAMERAS:
            assert not np.array_equal(initial[camera], obs[f"{camera}_depth"])
        return layout, np.stack(trajectory)
    finally:
        env.close()


def main():
    macros.IMAGE_CONVENTION = "opencv"
    first, trajectory = exercise(17)
    other, _ = exercise(23, HORIZON)
    repeat, replay = exercise(17)
    assert np.all(np.linalg.norm(first[:, :2] - other[:, :2], axis=1) > 1e-4)
    np.testing.assert_array_equal(first, repeat)
    np.testing.assert_array_equal(trajectory, replay)
    print(
        "ToolHang passed two RGB-D views, gripper direction, distinct layouts and 16-step replay."
    )


if __name__ == "__main__":
    main()
