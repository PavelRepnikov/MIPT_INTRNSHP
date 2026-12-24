"""Task selection, observation allowlist and private evaluator diagnostics."""

import hashlib
from importlib.metadata import version
from pathlib import Path

import numpy as np

from .policy import Camera, Observation
from .protocol import CAMERAS, RESOLUTION

WARMUPS = ("StackCube-v1", "StackPyramid-v1")
PEG = "PegInsertionSide-v1"
KITS = "AssemblingKits-v1"
PROCEDURAL = "ProceduralKits-v1"
TOOLHANG = "ToolHang"
ASSEMBLY = "ThreePieceAssembly_D2"
OSC_TASKS = (TOOLHANG, ASSEMBLY)
HORIZONS = {
    "StackCube-v1": 50,
    "StackPyramid-v1": 250,
    PEG: 100,
    KITS: 200,
    PROCEDURAL: 200,
    TOOLHANG: 1000,
    ASSEMBLY: 1000,
}
ROBOT = "panda_wristcam"
CONTROLLER = "pd_ee_delta_pose"


def settings(physics_only: bool, task: str | None = None) -> dict:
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
        if task == PEG:
            from mani_skill.utils.sapien_utils import look_at

            # The default close-up crops the peg tail at many reset poses.
            mount = look_at([0, -0.67, 0.33], [0, -0.035, 0.035])
            options["sensor_configs"]["base_camera"] = {
                "pose": mount.raw_pose[0].tolist(),
                "fov": 0.82,
            }
    return options


def make_env(task: str, physics_only: bool):
    if task == ASSEMBLY:
        from .assembly import ThreePieceAssembly

        return ThreePieceAssembly(physics_only)

    if task == TOOLHANG:
        from .toolhang import ToolHang

        return ToolHang(physics_only)

    import gymnasium as gym
    import mani_skill.envs  # noqa: F401  -- register the tasks
    from mani_skill import ASSET_DIR

    if task not in HORIZONS:
        raise ValueError(f"Unknown task {task}")
    if task == PROCEDURAL:
        from . import kits  # noqa: F401 -- register the explicitly modified task
    if task == KITS and not (ASSET_DIR / "tasks/assembling_kits/episodes.json").is_file():
        # ManiSkill would otherwise block on an interactive download prompt.
        raise FileNotFoundError(
            "Missing AssemblingKits-v1 assets. Run python -m mani_skill.utils.download_asset "
            "assembling_kits or explicitly select the separate ProceduralKits-v1 task."
        )
    env = gym.make(task, **settings(physics_only, task))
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
    if env.spec.id in OSC_TASKS:
        return env.metadata()
    asset = Path(env.unwrapped.agent.urdf_path)
    result = {
        "settings": settings(physics_only, env.spec.id),
        "robot_asset": asset.name,
        "robot_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        "control_hz": env.unwrapped.control_freq,
        "sim_hz": env.unwrapped.sim_freq,
        "versions": {
            name: version(name) for name in ("mani-skill", "sapien", "torch", "numpy", "gymnasium")
        },
    }
    if env.spec.id == PROCEDURAL:
        result["kit_generator_sha256"] = hashlib.sha256(
            Path(__file__).with_name("kits.py").read_bytes()
        ).hexdigest()
    if env.spec.id == KITS:
        path = env.unwrapped.asset_root / "episodes.json"
        result["kit_manifest_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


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


def observe(raw: dict | Observation, physics_only: bool) -> Observation:
    """Construct an allowlist from scratch. Never forward task-specific extra or info."""
    if isinstance(raw, Observation):
        # The robosuite adapter performs its own allowlisting and metric conversion.
        if bool(raw.cameras) == physics_only:
            raise ValueError("Observation does not match the requested camera mode")
        return raw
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
    """Include randomized object geometry and poses, excluding robot joint noise."""
    base, task = env.unwrapped, env.spec.id
    if task in OSC_TASKS:
        parts = [env.layout()]
    elif task == PEG:
        parts = [
            base.peg.pose.raw_pose,
            base.box.pose.raw_pose,
            base.peg_half_sizes,
            base.box_hole_offsets.raw_pose,
            base.box_hole_radii,
        ]
    elif task in (KITS, PROCEDURAL):
        parts = [base.obj.pose.raw_pose, base.object_ids, base.goal_pos, base.goal_rot]
        if task == PROCEDURAL:
            parts.append([base.kit_id])
        else:
            parts.extend(
                actor.pose.raw_pose
                for name, actor in sorted(base.scene.actors.items())
                if name.startswith("in_place_obj_")
            )
    else:
        parts = [base.cubeA.pose.raw_pose, base.cubeB.pose.raw_pose]
        if task == "StackPyramid-v1":
            parts.append(base.cubeC.pose.raw_pose)
    return hashlib.sha256(b"".join(array(part).tobytes() for part in parts)).hexdigest()


def milestones(env, info: dict) -> dict:
    """Private, post-action checks. These never feed the policy or alter success."""
    task, base = env.spec.id, env.unwrapped
    if task in WARMUPS:
        return {}
    if task in OSC_TASKS:
        return env.milestones()
    obj = base.peg if task == PEG else base.obj
    pos = array(obj.pose.p)[0]
    grasped = bool(base.agent.is_grasping(obj).item())
    rest_z = array(base.peg_half_sizes)[0, 2] if task == PEG else 0.02
    flags = {
        "near": np.linalg.norm(array(base.agent.tcp.pose.p)[0] - pos) < 0.06,
        "grasped": grasped,
        "lifted": grasped and pos[2] > rest_z + 0.03,
    }
    if task == PEG:
        x, y, z = array(info["peg_head_pos_at_hole"])[0]
        radius = base.box_hole_radii.item()
        flags["entered"] = x >= -base.peg_half_sizes[0, 0].item() and max(abs(y), abs(z)) <= radius
    else:
        flags["at_slot"] = info["pos_correct"].item()
        flags["aligned"] = flags["at_slot"] and info["rot_correct"].item()
    return flags
