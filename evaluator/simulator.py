"""All access to ManiSkill internals stays on the evaluator side."""

import hashlib
from importlib.metadata import version
from pathlib import Path

import numpy as np

from .policy import Camera, Observation

HORIZONS = {"StackCube-v1": 50, "StackPyramid-v1": 250}
CAMERAS = ("base_camera", "hand_camera")
RESOLUTION = 256
ROBOT = "panda_wristcam"
CONTROLLER = "pd_ee_delta_pose"


def settings(physics_only: bool) -> dict:
    options = {
        "num_envs": 1,
        "robot_uids": ROBOT,
        "control_mode": CONTROLLER,
        "sim_backend": "physx_cpu",
        "sim_config": {"sim_freq": 100, "control_freq": 20},
        "render_backend": "none" if physics_only else "gpu",
        "obs_mode": "state_dict" if physics_only else "rgb+depth",
        "reward_mode": "sparse",
        "reconfiguration_freq": 1,
        "enhanced_determinism": True,
    }
    if not physics_only:
        options["sensor_configs"] = {
            "width": RESOLUTION,
            "height": RESOLUTION,
            "shader_pack": "minimal",
        }
        options["human_render_camera_configs"] = {
            "width": 2 * RESOLUTION,
            "height": 2 * RESOLUTION,
            "shader_pack": "minimal",
        }
    return options


def make_env(task: str, physics_only: bool):
    import gymnasium as gym
    import mani_skill.envs  # noqa: F401  -- register the tasks

    if task not in HORIZONS:
        raise ValueError(f"Unknown warm-up task {task}")
    env = gym.make(task, **settings(physics_only))
    space = env.unwrapped.single_action_space
    if (
        gym.spec(task).max_episode_steps != HORIZONS[task]
        or space.shape != (7,)
        or not (space.low == -1).all()
        or not (space.high == 1).all()
    ):
        env.close()
        raise RuntimeError(f"Unexpected horizon or action space for {task}")
    return env


def metadata(env, physics_only: bool) -> dict:
    asset = Path(env.unwrapped.agent.urdf_path)
    return {
        "settings": settings(physics_only),
        "robot_asset": asset.name,
        "robot_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        "control_hz": env.unwrapped.control_freq,
        "sim_hz": env.unwrapped.sim_freq,
        "versions": {
            name: version(name) for name in ("mani-skill", "sapien", "torch", "numpy", "gymnasium")
        },
    }


def array(value) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value)


def _sample(batch, shape: tuple[int, ...]) -> np.ndarray:
    data = array(batch)
    if data.shape != (1, *shape) or not np.isfinite(data).all():
        raise ValueError(f"Expected finite sensor batch (1, {shape}), got {data.shape}")
    # No views into the simulator, including when a CPU tensor already backs the array.
    return data[0].copy()


def observe(raw: dict, physics_only: bool) -> Observation:
    """Construct an allowlist from scratch. Never forward task-specific extra or info."""
    cameras = {}
    if not physics_only:
        for name in CAMERAS:
            data = raw["sensor_data"][name]
            params = raw["sensor_param"][name]
            rgb = _sample(data["rgb"], (RESOLUTION, RESOLUTION, 3))
            depth = _sample(data["depth"], (RESOLUTION, RESOLUTION, 1))
            if rgb.dtype != np.uint8 or depth.dtype not in (np.int16, np.uint16):
                raise ValueError("Unexpected RGB or millimeter depth format")
            cameras[name] = Camera(
                rgb=rgb,
                depth_m=depth[..., 0].astype(np.float32).clip(min=0) / 1000,
                intrinsic_cv=_sample(params["intrinsic_cv"], (3, 3)),
                extrinsic_cv=_sample(params["extrinsic_cv"], (3, 4)),
            )
    return Observation(
        qpos=_sample(raw["agent"]["qpos"], (9,)),
        qvel=_sample(raw["agent"]["qvel"], (9,)),
        cameras=cameras,
    )


def state_hash(env) -> str:
    """Private, exact digest of the simulated state, including object and robot motion."""
    state = array(env.unwrapped.get_state())
    if not np.isfinite(state).all():
        raise RuntimeError("Non-finite simulator state")
    return hashlib.sha256(state.tobytes()).hexdigest()


def layout_hash(env) -> str:
    """Fingerprint just the cubes so joint noise cannot pass a layout diversity check."""
    poses = [array(env.unwrapped.cubeA.pose.raw_pose), array(env.unwrapped.cubeB.pose.raw_pose)]
    if env.spec.id == "StackPyramid-v1":
        poses.append(array(env.unwrapped.cubeC.pose.raw_pose))
    return hashlib.sha256(np.concatenate(poses, axis=-1).tobytes()).hexdigest()
