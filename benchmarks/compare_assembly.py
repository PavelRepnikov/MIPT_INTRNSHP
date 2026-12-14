"""Cross-check the D2 port against a local, SHA-256 pinned MimicGen checkout.

This optional developer check executes the verified upstream environment.
It does not load candidates, contact a provider or download dependencies.
"""

import argparse
import ast
import hashlib
from contextlib import closing
from pathlib import Path

import numpy as np

from evaluator import protocol
from evaluator.assembly import ThreePieceAssembly
from evaluator.osc import SingleSample

ENV = "envs/robosuite/"
OBJECT = "models/robosuite/objects/composite/box_pattern_object.py"
PINS = {
    OBJECT: "e491dd29c6d81b1ad6c625995561c582a387e7c5b4865b896c34c28d35028715",
    ENV
    + "single_arm_env_mg.py": "933a4e2f6cfb3560f49a980599a40d0b929269027c7e185b33a93f3c93ee6999",
    ENV
    + "three_piece_assembly.py": "40bd5a4956bbdde5c194b5ff87309d98172a12ada7eb548cb206e86fcf418eba",
}


def reference(checkout):
    from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
    from robosuite.utils.mjcf_utils import string_to_array

    sources = {}
    for name, digest in PINS.items():
        data = (checkout / "mimicgen" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected MimicGen source for {name}")
        sources[name] = data.decode()

    # Supply the removed SingleArmEnv class, the 1.5 sampler RNG and the
    # upstream camera method without importing the optional task zoo.
    ns = {"__name__": "pinned_reference", "string_to_array": string_to_array}
    module = ast.parse(sources[ENV + "single_arm_env_mg.py"])
    camera = next(
        node
        for node in ast.walk(module)
        if isinstance(node, ast.FunctionDef) and node.name == "_add_agentview_full_camera"
    )
    exec(ast.unparse(camera), ns)  # noqa: S102 - SHA-256 verified upstream method
    exec(sources[OBJECT], ns)  # noqa: S102 - SHA-256 verified upstream object

    class SingleArm(ManipulationEnv):
        _add_agentview_full_camera = ns[camera.name]

        def __init__(self, *, mount_types, **kwargs):
            super().__init__(seed=self.scene, base_types=mount_types, lite_physics=False, **kwargs)

    ns["SingleArmEnv_MG"] = SingleArm
    original = sources[ENV + "three_piece_assembly.py"]
    code = "\n".join(
        line for line in original.splitlines() if not line.startswith("from mimicgen.")
    )
    exec(  # noqa: S102 - SHA-256 verified task with only the RNG binding changed
        code.replace("sampler=UniformRandomSampler(", "sampler=UniformRandomSampler(rng=self.rng,"),
        ns,
    )

    class Pinned(SingleSample, ns["ThreePieceAssembly_D2"]):
        def __init__(self, *, seed, lite_physics, **options):
            self.scene = seed
            super().__init__(renderer="mjviewer", **options)

    return Pinned


def compare(env, pinned, seed, rng):
    dry = env.physics_only
    obs, _ = env.reset(seed=seed, options={})
    task = env.native
    with closing(pinned(seed=seed, **env.options)) as ref:
        original = ref.reset()
        for key in (
            "body_mass",
            "body_inertia",
            "geom_pos",
            "geom_size",
            "geom_friction",
            "geom_quat",
            "geom_type",
            "geom_contype",
            "geom_conaffinity",
            "body_pos",
            "body_quat",
            "site_pos",
            "dof_damping",
        ):
            np.testing.assert_array_equal(
                getattr(task.sim.model._model, key), getattr(ref.sim.model._model, key), err_msg=key
            )
        np.testing.assert_equal(
            protocol.encode(obs, dry), protocol.encode(env._observe(original), dry)
        )
        for _ in range(24):
            action = rng.uniform(-1, 1, size=7)
            a, b = task.step(action), ref.step(action)
            np.testing.assert_array_equal(task.sim.data.qpos, ref.sim.data.qpos)
            np.testing.assert_equal(a[1], b[1])
            np.testing.assert_equal(
                protocol.encode(env._observe(a[0]), dry), protocol.encode(env._observe(b[0]), dry)
            )

        # Vary positions around all three thresholds *after* rollout. These
        # are predicate fixtures, never actions or examples for the search.
        base, first, second = (ref.sim.data.body_xpos[ref.obj_body_id[k]] for k in env.layout_names)
        hits = 0
        for _ in range(500):
            first[:] = base + rng.uniform(-0.027, 0.027, size=3)
            second[:] = first + rng.uniform(-0.027, 0.027, size=3)
            second[2] = base[2] + 0.08 + rng.uniform(-0.027, 0.027)
            for name in env.layout_names:
                env._position(name)[:] = ref.sim.data.body_xpos[ref.obj_body_id[name]]
            np.testing.assert_equal(
                task._check_first_piece_is_assembled(), ref._check_first_piece_is_assembled()
            )
            np.testing.assert_equal(task._check_success(), ref._check_success())
            hits += int(task._check_success())
        if not 0 < hits < 500:
            raise AssertionError("Predicate check needs both positive and negative examples")
        print(f"Seed {seed} matched 25 frames, 500 scoring fixtures, {hits} positive")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    pinned = reference(parser.parse_args().checkout)
    rng = np.random.default_rng(72)
    for seed in (17, 23, 1, 0, 3):
        with closing(ThreePieceAssembly(physics_only=seed != 17)) as env:
            compare(env, pinned, seed, rng)


if __name__ == "__main__":
    main()
