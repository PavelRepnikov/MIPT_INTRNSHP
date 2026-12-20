"""Independent D2 checks never change the definition of a native benchmark win."""

import numpy as np
import pytest

from discovery import settling
from evaluator import simulator as sim


def sample():
    parts = np.array([[0, 0, 0.819], [0.010, 0, 0.851], [0.010, 0.012, 0.907]])
    axes = np.array([[1, 0, 0], [1, 0, 0], [0, -1, 0]])
    return settling.distances(parts, axes, 0.8)


def test_orientation_and_insert_height_do_not_change_the_goal():
    values = sample()
    assert values == pytest.approx(
        {
            "base_insert_mm": 10,
            "insert_cap_mm": 12,
            "cap_error_mm": 8,
            "insert_z_mm": 51,
            "angle_deg": 90,
        }
    )
    assert settling.aligned(values)
    assert settling.aligned({**values, "insert_z_mm": 120, "angle_deg": 0})
    for key in ("base_insert_mm", "insert_cap_mm", "cap_error_mm"):
        assert not settling.aligned({**values, key: 20})
    assert not settling.aligned({**values, "cap_error_mm": -20})


def test_each_distinct_episode_counts_once_even_if_selected_by_two_pools():
    job = {"assignments": ["local", "transfer"], "stage": "test", "commands": 342}
    yes = sample()
    observations = [yes] * 20
    observations[2] = {**yes, "cap_error_mm": -31}
    row = {**job, "before": yes, "samples": observations}
    result = settling.tabulate([job], [row])
    assert result[0]["first_loss_ms"] == 150
    assert settling.summary(result) == {
        "replays": 1,
        "commands": 342,
        "after_1s": 1,
        "every_sample": 0,
        "additional_physics_steps": 500,
        "by_stage": {"test": 1},
    }
    with pytest.raises(ValueError):
        settling.tabulate([job], [{**row, "samples": observations[:19]}])
    with pytest.raises(ValueError):
        settling.tabulate([job], [{**row, "before": observations[2]}])


@pytest.mark.sim
def test_passive_dynamics_use_no_actions_and_keep_part_velocity():
    # A deliberately moving state on a development layout. No pilot programs or trials.
    env = sim.make_env(sim.ASSEMBLY, True)
    try:
        env.reset(seed=17, options={"reconfigure": True})
        native = env.native
        physics = native.sim
        for key, z in zip(settling.PARTS, (0.019, 0.051, 0.115), strict=True):
            obj = getattr(native, key)
            pos = native.table_offset + np.array((0.16, 0.12, z))
            physics.data.set_joint_qpos(obj.joints[0], np.r_[pos, 1, 0, 0, 0])
        physics.data.set_joint_qvel(native.piece_2.joints[0], np.array([0, 0.8, 0.5, 0, 0, 0]))
        physics.forward()
        start = settling.measure(native)
        assert settling.aligned(start)
        observations = settling.settle(native)
        assert len(observations) == 20
        assert not settling.aligned(observations[0])
        assert physics.data._data.time == pytest.approx(1)
        assert native.timestep == 0
        env.reset(seed=17, options={"reconfigure": True})
        assert not settling.aligned(settling.measure(env.native))
    finally:
        env.close()
