"""Arbitrary controllers, unsafe inputs, numeric shadow channel and score separation."""

import numpy as np
import pytest

from discovery import probes, program, sensors
from evaluator import policy, protocol, sandbox
from evaluator import simulator as sim
from search.resets import MatchedStarts
from tests.fakes import Environment

TEXT = """# HYPOTHESIS: test an instrument
# EXPECT: observe a change
# VARIANTS: three different signals
def arbitrary_name(x):
    return [0.0, 0.1, 0.2][x]

def act(obs):
    step = mem.get("step", 0)
    mem["step"] = step + 1
    if step == 1:
        trace(8, -0.5, 0, V, 123.125)
    else:
        trace(1, step)
    return [arbitrary_name(V)] * 7
"""


class Sensors(Environment):
    def reset(self, seed, options):
        _, info = super().reset(seed, options)
        self.obs = policy.Observation(
            np.zeros(9, dtype=np.float32),
            np.zeros(9, dtype=np.float32),
            {
                name: policy.Camera(
                    np.zeros((256, 256, 3), dtype=np.uint8),
                    np.zeros((256, 256), dtype=np.float32),
                    np.eye(3, dtype=np.float32),
                    np.zeros((3, 4), dtype=np.float32),
                )
                for name in protocol.CAMERAS
            },
        )
        return self.obs, info

    def step(self, action):
        _, *rest = super().step(action)
        return self.obs, *rest


def test_free_structure_and_hypotheses():
    result = program.inspect(TEXT)
    assert result["variants"] == 3 and result["probe"]
    assert result["functions"] == ["arbitrary_name", "act"]
    assert result["identity"] == program.inspect("```python\n" + TEXT + "```")["identity"]
    numeric = program.inspect(TEXT.replace("0.1,", "0.3,"))
    assert numeric["identity"] != result["identity"]
    assert numeric["without_numbers"] == result["without_numbers"]
    assert program.notes(TEXT)["hypothesis"] == "test an instrument"
    assert program.inspect("def act(obs): return [0]*7")["variants"] == 1
    with pytest.raises(ValueError):
        program.bind(TEXT, True)
    with pytest.raises(ValueError):
        program.bind(TEXT, 3)


@pytest.mark.parametrize(
    "text",
    [
        "x = 0",
        "def act(): pass",
        "def act(obs): return obs.__dict__",
        "def act(obs): import os",
        "def act(obs): return robot.secret(obs)",
        "def act(obs): open('/tmp')",
        "def act(obs): globals()",
        "def act(obs): return unknown",
        "def act(obs): V = 2",
        "def act(obs): return robot.move([], [], [], -1)",
        "def act(obs): return robot.point_cloud('base_camera')",
        "def act(obs): pass\ndef act(obs): pass",
        "def trace(a): pass\ndef act(obs): pass",
        "def act(obs):\n return 0\n" + "#" * 25000,
        "def act(obs):\n  break",
    ],
)
def test_bad_proposals_cannot_execute(text):
    with pytest.raises(ValueError):
        program.inspect(text)


def test_diagnostics_do_not_steer_even_if_they_are_invalid(monkeypatch):
    monkeypatch.setattr(sim, "metadata", lambda *_: {})

    def attempt(text, *, enabled=True):
        env = Sensors(stop=3, success=True)
        env.capture = {}
        return sensors.evaluate(env, program.bind(text, 2), 1, probe=enabled)

    a = attempt(TEXT)
    b = attempt(TEXT, enabled=False)
    c = attempt(TEXT.replace("trace(8,", "trace(-1,"))
    for entry in a, b, c:
        assert entry["success"] and entry["episode"]["actions"] == b["episode"]["actions"]
    assert sensors.public(a)["readings"] == [[0, 1], [1, 8, -0.5, 0.0, 2.0, 123.125], [2, 1, 2.0]]
    assert sensors.public(c)["readings"] == "unavailable"
    assert "readings" not in sensors.public(b)
    assert a["episode"]["state_hashes"] == c["episode"]["state_hashes"]


def test_exact_reproduction_required():
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})
    with probes.worker(env.spec.id, program.bind(TEXT, 0)) as worker:
        worker.observe(obs)
        worker.observe(obs)
        assert worker.finish([[0] * 7])["events"]
        assert worker.finish([[1] * 7])["status"] == "diverged"
        assert not worker.finish([[1] * 7])["events"]


def test_trace_not_a_state_or_reward_channel(monkeypatch):
    monkeypatch.setattr(sim, "metadata", lambda *_: {})
    env = Sensors()
    env.capture = {}
    text = "def act(obs):\n    if mem: raise ValueError('secret')\n    mem[0]=1\n    return [0]*7"
    item = sensors.evaluate(env, program.bind(text, 0), 333, probe=True)
    item["episode"]["milestones"] = {"grasped": 2, "secret": "POSE"}
    item["fault"]["unknown"] = "HIDDEN"
    report = sensors.public(item)
    assert report["error"] == "ValueError" and report["line"] == 2
    assert report["steps"] == 1 and report["result"] == "policy_error"
    assert {"steps", "result", "hand", "error", "line", "readings"} == set(report)
    assert all(v not in str(report) for v in ("333", "HIDDEN", "secret", "POSE", "grasped"))
    item["episode"]["outcome"] = "private"
    with pytest.raises(ValueError):
        sensors.public(item)


def test_shadow_uses_the_same_linux_isolation(monkeypatch):
    monkeypatch.setattr(sandbox, "_command", lambda *_: ["/bin/false"])
    with pytest.raises(sandbox.SandboxUnavailable), probes.worker(sim.PEG, b""):
        pytest.fail("unavailable worker")


@pytest.mark.sim
@pytest.mark.parametrize("task", [sim.PEG, sim.PROCEDURAL, sim.ASSEMBLY, sim.TOOLHANG])
def test_real_sensors_in_the_model_trace(tmp_path, task):
    text = """def act(obs):
    trace(1, np.mean(obs.cameras['base_camera'].rgb), robot.fk(obs.qpos)[2,3])
    return robot.gripper(robot.OPEN)
"""
    program.inspect(text)
    env = MatchedStarts(sim.make_env(task, False), tmp_path)
    try:
        item = sensors.evaluate(env, program.bind(text, 0), 0, probe=True, steps=4)
        readings = sensors.public(item)["readings"]
        assert [x[:2] for x in readings] == [[i, 1] for i in range(4)]
        assert all(0 < x[2] < 256 and x[3] > 0 for x in readings)
    finally:
        env.close()
