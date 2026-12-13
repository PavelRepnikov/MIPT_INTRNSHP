"""Adapter for the pinned robosuite Panda and MuJoCo ToolHang task."""

import gc
import hashlib
import os
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("PYOPENGL_PLATFORM", "egl")

import mujoco
import numpy as np
import robosuite
from robosuite import macros
from robosuite.environments.manipulation.tool_hang import ToolHang as NativeToolHang
from robosuite.utils.camera_utils import (
    get_camera_extrinsic_matrix,
    get_camera_intrinsic_matrix,
    get_real_depth_map,
)

from .policy import Camera, Observation
from .protocol import CAMERAS, RESOLUTION

VIEWS = ("agentview", "robot0_eye_in_hand")
HORIZON = 1000
CONTROL_HZ = 20
OFFSAMPLES = 0


class _SingleSampleToolHang(NativeToolHang):
    def _initialize_sim(self, xml_string=None):
        super()._initialize_sim(xml_string)
        # Set before the offscreen framebuffer is allocated. With four samples
        # two wrist pixels varied by one RGB level even at a frozen reset.
        self.sim.model.vis.quality.offsamples = OFFSAMPLES


def _prepare_egl():
    # A closed SAPIEN scene can survive in a reference cycle. Its headless
    # renderer can then tear down the shared EGL display during the next task.
    # Finish those finalizers before robosuite makes a new context current.
    gc.collect()
    from robosuite.renderers.context.egl_context import EGL, EGL_DISPLAY

    # robosuite caches this handle across environments. eglInitialize is
    # idempotent on a live display and restores one terminated between tasks.
    if EGL_DISPLAY is not None and not EGL.eglInitialize(EGL_DISPLAY, None, None):
        raise RuntimeError("Could not reinitialize the robosuite EGL display")


def _camera(env, raw, name):
    rgb = raw[name + "_image"]
    depth = raw[name + "_depth"]
    if (
        rgb.shape != (RESOLUTION, RESOLUTION, 3)
        or rgb.dtype != np.uint8
        or depth.shape != (RESOLUTION, RESOLUTION, 1)
        or not (depth.min() >= 0 and depth.max() <= 1)
    ):
        raise ValueError(f"Invalid {name} RGB-D at step {env.timestep}")
    depth_m = get_real_depth_map(env.sim, depth[..., 0])
    # robosuite returns world-from-camera. Our public positions are relative to
    # the center of the tabletop, with z=0 on the surface, in OpenCV convention.
    pose = get_camera_extrinsic_matrix(env.sim, name)
    pose[:3, 3] -= env.table_offset
    extrinsic = np.linalg.inv(pose)[:3]
    intrinsic = get_camera_intrinsic_matrix(env.sim, name, RESOLUTION, RESOLUTION)
    if not all(np.isfinite(a).all() for a in (depth_m, intrinsic, extrinsic)):
        raise ValueError("Non-finite depth or camera calibration")
    return Camera(
        rgb.copy(),
        depth_m.astype(np.float32),
        intrinsic.astype(np.float32),
        extrinsic.astype(np.float32),
    )


def _joints(raw, kind):
    arm, hand = raw[f"robot0_joint_{kind}"], raw[f"robot0_gripper_q{kind}"]
    if arm.shape != (7,) or hand.shape != (2,):
        raise ValueError("Expected seven arm joints and two fingers")
    values = np.concatenate((arm, hand)).astype(np.float32)
    # MuJoCo models the second finger with a negative opening direction.
    values[-1] *= -1
    if not np.isfinite(values).all():
        raise ValueError("Non-finite joint observation")
    return values


class ToolHang:
    """Expose the subset of Gym used by the evaluator. Rebuild on every seed."""

    spec = SimpleNamespace(id="ToolHang")
    control_freq = CONTROL_HZ

    def __init__(self, physics_only):
        self.physics_only = physics_only
        self.native = None
        self.options = {
            "robots": "Panda",
            "control_freq": CONTROL_HZ,
            "horizon": HORIZON,
            "has_renderer": False,
            "has_offscreen_renderer": not physics_only,
            "hard_reset": False,
            "use_object_obs": False,
            "use_camera_obs": not physics_only,
            "camera_names": list(VIEWS),
            "camera_heights": RESOLUTION,
            "camera_widths": RESOLUTION,
            "camera_depths": True,
            "camera_segmentations": None,
        }

    @property
    def unwrapped(self):
        return self

    def metadata(self):
        root = Path(robosuite.__file__).parent
        files = (
            "models/assets/robots/panda/robot.xml",
            "models/assets/grippers/panda_gripper.xml",
            "controllers/config/robots/default_panda.json",
            "environments/manipulation/tool_hang.py",
        )
        return {
            "settings": {
                **self.options,
                "render_backend": "none" if self.physics_only else os.environ["MUJOCO_GL"],
                "offsamples": OFFSAMPLES,
                "image_convention": "opencv",
                "control_mode": "OSC_POSE",
            },
            "asset_sha256": {
                file: hashlib.sha256((root / file).read_bytes()).hexdigest() for file in files
            },
            "control_hz": self.control_freq,
            "sim_hz": 500,
            "versions": {key: version(key) for key in ("robosuite", "mujoco", "numpy", "numba")},
        }

    def _observe(self, raw):
        cameras = {}
        if not self.physics_only:
            cameras = {
                key: _camera(self.native, raw, name)
                for key, name in zip(CAMERAS, VIEWS, strict=True)
            }
        return Observation(_joints(raw, "pos"), _joints(raw, "vel"), cameras)

    def reset(self, *, seed, options):
        if self.native is None and not self.physics_only and os.environ["MUJOCO_GL"] == "egl":
            _prepare_egl()
        self.close()
        macros.IMAGE_CONVENTION = "opencv"
        # A hard reset would also recreate the EGL renderer on the first frame.
        env = self.native = _SingleSampleToolHang(seed=seed, **self.options)
        raw = env.reset()
        if not self.physics_only and env.sim._render_context_offscreen.con.offSamples != OFFSAMPLES:
            raise RuntimeError("Unexpected ToolHang framebuffer sampling")
        controller = env.robots[0].part_controllers["right"]
        if (
            env.action_dim != 7
            or controller.name != "OSC_POSE"
            or env.horizon != HORIZON
            or env.sim.model.opt.timestep != 0.002
            or not np.allclose(controller.output_max, [0.05] * 3 + [0.5] * 3)
            or not np.allclose(env.robots[0].base_pos - env.table_offset, [-0.56, 0, 0.112])
        ):
            raise RuntimeError("Unexpected ToolHang controller, mount or timing")
        self.start_z = {name: self._position(name)[2] for name in ("frame", "tool")}
        return self._observe(raw), {"reconfigure": True}

    def _position(self, name):
        return self.native.sim.data.body_xpos[self.native.obj_body_id[name]]

    def step(self, action):
        command = action.astype(float)
        command[-1] *= -1
        obs, reward, done, _ = self.native.step(command)
        # Native done denotes only the time limit. Do not equate reward with success.
        success = bool(self.native._check_success())
        return self._observe(obs), reward, success, bool(done), {"success": success}

    def milestones(self):
        env = self.native
        robot = env.robots[0]
        tcp = env.sim.data.site_xpos[robot.eef_site_id["right"]]
        flags = {"assembled": env._check_frame_assembled(), "hanging": env._check_tool_on_frame()}
        for name in ("frame", "tool"):
            pos = self._position(name)
            grasp = env._check_grasp(robot.gripper, getattr(env, name))
            flags[f"{name}_near"] = np.linalg.norm(pos - tcp) < 0.06
            flags[f"{name}_grasped"] = grasp
            flags[f"{name}_lifted"] = grasp and pos[2] > self.start_z[name] + 0.03
        return flags

    def layout(self):
        env = self.native
        ids = [env.obj_body_id[key] for key in ("stand", "frame", "tool")]
        data = env.sim.data
        return np.hstack((data.body_xpos[ids], data.body_xquat[ids]))

    def get_state(self):
        sim = self.native.sim
        spec = mujoco.mjtState.mjSTATE_INTEGRATION
        state = np.empty(mujoco.mj_stateSize(sim.model._model, spec))
        mujoco.mj_getState(sim.model._model, sim.data._data, state, spec)
        return state

    def render_rgb_array(self):
        pixels = self.native.sim.render(
            width=2 * RESOLUTION, height=2 * RESOLUTION, camera_name="frontview"
        )
        return pixels[None, ::-1].copy()

    def close(self):
        if self.native is not None:
            self.native.close()
            self.native = None
