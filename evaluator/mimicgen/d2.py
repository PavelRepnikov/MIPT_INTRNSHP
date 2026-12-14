# Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
#
# Licensed under the NVIDIA Source Code License [see LICENSE for details].

"""MimicGen ThreePieceAssembly_D2 ported to robosuite 1.5.

Derived from three_piece_assembly.py, single_arm_env_mg.py (full camera)
and box_pattern_object.py at NVlabs/mimicgen, revision below. Only D2,
the Panda and sparse rewards are used. Object observables are disabled.
"""

import numpy as np
from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
from robosuite.models.arenas import TableArena
from robosuite.models.objects import CompositeObject
from robosuite.models.tasks import ManipulationTask
from robosuite.utils.mjcf_utils import CustomMaterial
from robosuite.utils.placement_samplers import SequentialCompositeSampler, UniformRandomSampler

REVISION = "c0fbff22ba40060f05a917a80817f3f5c20731e7"
NAMES = ("base", "piece_1", "piece_2")
SECOND_HALF = 0.020


def _piece(name, pattern, half, density, material):
    # The upstream BoxPatternObject interprets *every* positive voxel (even
    # a value of 0.9) as a full box. The order of the axes is z, x, y.
    layers, nx, ny = pattern.shape
    cells = np.argwhere(pattern > 0).tolist()
    count = len(cells)
    obj = CompositeObject(
        name=name,
        total_size=[nx * half, ny * half, layers * half],
        locations_relative_to_center=False,
        obj_types="all",
        density=density,
        geom_types=["box"] * count,
        geom_locations=[(x * 2 * half, y * 2 * half, z * 2 * half) for z, x, y in cells],
        geom_quats=[(1, 0, 0, 0)] * count,
        geom_sizes=[(half,) * 3] * count,
        geom_names=[f"{z}_{x}_{y}" for z, x, y in cells],
        geom_rgbas=[None] * count,
        geom_materials=[material.name] * count,
        geom_frictions=[None] * count,
    )
    obj.append_material(material)
    return obj


class AssemblyD2(ManipulationEnv):
    def __init__(self, *, use_object_obs, **kwargs):
        if use_object_obs:
            raise ValueError("Object observations are disabled")
        self.table_offset = np.array([0.0, 0.0, 0.8])
        super().__init__(**kwargs)

    def _load_model(self):
        super()._load_model()
        robot = self.robots[0].robot_model
        robot.set_base_xpos(robot.base_xpos_offset["table"](0.8))
        table = TableArena(
            table_full_size=(0.8, 0.8, 0.05),
            table_friction=(1.0, 0.005, 0.0001),
            table_offset=self.table_offset,
        )
        table.set_origin([0, 0, 0])
        # MimicGen makes the wide tabletop camera the default agent view.
        table.set_camera(
            camera_name="agentview",
            pos=[0.753078462147161, 2.062036796036723e-08, 1.5194726087166726],
            quat=[0.6432409286499023, 0.293668270111084, 0.2936684489250183, 0.6432408690452576],
        )
        wood = CustomMaterial(
            texture="WoodRed",
            tex_name="redwood",
            mat_name="redwood_mat",
            tex_attrib={"type": "cube"},
            mat_attrib={"texrepeat": "1 1", "specular": "0.4", "shininess": "0.1"},
        )
        base = np.ones((1, 5, 5))
        base[:, 1:4, 1:4] = 0
        first = np.zeros((3, 3, 3))
        first[0] = 1
        first[1:, 1, :] = 0.9
        second = np.zeros((4, 3, 3))
        second[:3] = 1
        second[:2, 1, :] = 0
        second[3, 1, 1] = 1
        self.base = _piece("base", base, 0.019, 10000.0, wood)
        self.piece_1 = _piece("piece_1", first, 0.017, 100.0, wood)
        self.piece_2 = _piece("piece_2", second, SECOND_HALF, 100.0, wood)
        parts = [self.base, self.piece_1, self.piece_2]
        self.placement_initializer = SequentialCompositeSampler(name="ObjectSampler")
        for part in parts:
            yaw = (-np.pi / 4, np.pi / 4)
            if part is not self.base:
                yaw = (1.5708 - np.pi / 2, 1.5708 + np.pi / 2)
            self.placement_initializer.append_sampler(
                sampler=UniformRandomSampler(
                    name=part.name,
                    mujoco_objects=part,
                    x_range=(-0.22, 0.22),
                    y_range=(-0.22, 0.22),
                    rotation=yaw,
                    rotation_axis="z",
                    ensure_object_boundary_in_range=False,
                    ensure_valid_placement=True,
                    reference_pos=self.table_offset,
                    z_offset=0.001,
                    rng=self.rng,
                )
            )
        self.model = ManipulationTask(
            mujoco_arena=table, mujoco_robots=[robot], mujoco_objects=parts
        )

    def _setup_references(self):
        super()._setup_references()
        self.obj_body_id = {
            key: self.sim.model.body_name2id(getattr(self, key).root_body) for key in NAMES
        }

    def _reset_internal(self):
        super()._reset_internal()
        if not self.deterministic_reset:
            for position, quat, part in self.placement_initializer.sample().values():
                self.sim.data.set_joint_qpos(part.joints[0], np.r_[position, quat])

    def _free(self, part):
        return not self._check_grasp(self.robots[0].gripper, part.contact_geoms)

    def _check_first_piece_is_assembled(self):
        p = self.sim.data.body_xpos
        base, first, _ = (p[self.obj_body_id[key]] for key in NAMES)
        return bool(np.linalg.norm(first[:2] - base[:2]) < 0.02 and self._free(self.piece_1))

    def _check_success(self):
        # Preserve the upstream thresholds, including the absence of an
        # orientation or first-piece height test. No partial credit.
        p = self.sim.data.body_xpos
        base, first, second = (p[self.obj_body_id[key]] for key in NAMES)
        return bool(
            self._check_first_piece_is_assembled()
            and np.linalg.norm(first[:2] - second[:2]) < 0.02
            and abs(second[2] - (base[2] + 4 * SECOND_HALF)) < 0.02
            and self._free(self.piece_2)
        )

    def reward(self, action=None):
        return float(self._check_success())
