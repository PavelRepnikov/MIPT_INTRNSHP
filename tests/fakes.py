"""Small evaluator doubles for unit and isolation checks."""

from types import SimpleNamespace

import numpy as np


def raw_observation():
    return {
        "agent": {"qpos": np.zeros((1, 9)), "qvel": np.zeros((1, 9)), "hidden": 1},
        "extra": {"cubeA_pose": "private", "goal": "private"},
    }


class Environment:
    """Small deterministic double with high rewards even on failure."""

    spec = SimpleNamespace(id="StackCube-v1")

    def __init__(self, *, stop=100, success=False, truncated=False):
        self.unwrapped = self
        self.stop, self.success, self.truncated = stop, success, truncated
        self.cubeA = SimpleNamespace(pose=SimpleNamespace(raw_pose=np.zeros((1, 7))))
        self.cubeB = SimpleNamespace(pose=SimpleNamespace(raw_pose=np.zeros((1, 7))))

    def reset(self, seed, options):
        assert options == {"reconfigure": True}
        self.state = np.array([seed, 0.0, 0.0])
        self.cubeA.pose.raw_pose[0, 0] = seed
        return raw_observation(), {"reconfigure": True}

    def step(self, action):
        assert action.shape == (7,) and action.dtype == np.float32
        self.state[1] += 1
        self.state[2] += action.sum()
        done = self.state[1] == self.stop
        info = {"success": np.array([done and self.success]), "hidden": "private"}
        return raw_observation(), 999, np.array([done]), np.array([self.truncated]), info

    def get_state(self):
        return self.state
