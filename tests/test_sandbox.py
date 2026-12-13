"""Use real isolated workers with a lightweight simulator double."""

import json
import sys
import time
from pathlib import Path

import pytest

from evaluator import __main__ as cli
from evaluator import protocol, recording, sandbox, simulator
from evaluator.rollout import EvaluationError
from tests.fakes import Environment


def evaluate(source, *, seed=123, steps=2, timeout=1.0):
    return sandbox.run_candidate(
        Environment(),
        source.encode(),
        seed=seed,
        max_steps=steps,
        physics_only=True,
        policy_timeout_s=timeout,
    )


def test_worker_context_is_private_and_os_limits_are_active(tmp_path, monkeypatch):
    canary = tmp_path / "host-only"
    canary.write_text("test-only-value")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy-credential")
    monkeypatch.setenv("UNRELATED_SECRET", "dummy-value")
    source = f"""
import os, sys, socket
assert not set(os.environ).intersection(("DEEPSEEK_API_KEY", "UNRELATED_SECRET", "HOME"))
assert not set(sys.modules).intersection((
    "evaluator.simulator", "evaluator.rollout", "evaluator.recording", "mani_skill", "torch"
))
assert all("seed" not in arg and ".py" not in arg for arg in sys.argv[1:])
def denied(call):
    try:
        call()
    except PermissionError:
        return
    raise AssertionError
denied(lambda: open({str(canary)!r}))
denied(lambda: open("/output", "w"))
denied(lambda: os.listdir("/proc"))
denied(socket.socket)
denied(lambda: socket.socket(socket.AF_UNIX))
denied(os.fork)
def act(obs):
    assert set(vars(obs)) == {{"qpos", "qvel", "cameras"}} and not obs.cameras
    assert not obs.qpos.flags.writeable and not obs.qvel.flags.writeable
    assert not set(globals()).intersection(("env", "task", "info", "reward", "seed"))
    return robot.gripper(robot.CLOSE)
"""
    episode = evaluate(source)
    assert episode.outcome == "step_limit"
    assert episode.actions == [[0] * 6 + [-1]] * 2
    assert canary.read_text() == "test-only-value"


def test_state_persists_only_within_one_episode():
    source = """
n = 0
def act(obs):
    global n
    n += 1
    return [n / 10] * 7
"""
    first, second = evaluate(source), evaluate(source, seed=456)
    assert first.actions == second.actions
    assert [a[0] for a in first.actions] == pytest.approx([0.1, 0.2])


@pytest.mark.parametrize(
    "source, outcome, error",
    [
        ("bad syntax", "policy_error", "CandidateSourceError"),
        ("x = 0", "policy_error", "CandidateSourceError"),
        ("def act(o): raise RuntimeError('private')", "policy_error", "CandidateException"),
        ("import os; os._exit(1)", "policy_error", "CandidateExited"),
        ("np.empty(1024**3, dtype='u1')", "policy_error", "CandidateMemoryLimit"),
        ("def act(o): return [0]*8", "invalid_action", None),
        ("def act(o): return [np.nan]*7", "invalid_action", None),
        ("def act(o): return [1.01]*7", "invalid_action", None),
        ("def act(o): return ['1']*7", "invalid_action", None),
        ("def act(o): return [True]*7", "invalid_action", None),
    ],
)
def test_broken_candidates_score_one_unsuccessful_attempt(source, outcome, error):
    ep = evaluate(source)
    assert (ep.outcome, ep.error_type) == (outcome, error)
    assert not ep.success and not ep.actions and len(ep.state_hashes) == 1
    assert "private" not in repr(ep)


@pytest.mark.parametrize(
    "source",
    [
        "while True: pass",
        "def act(o):\n    while True: pass",
        "import time\ndef act(o): time.sleep(20)",
        "import os\ndef act(o): os.read(0, 1)",
    ],
)
def test_parent_interrupts_stalled_workers_and_recovers(source):
    started = time.monotonic()
    ep = evaluate(source, timeout=0.075)
    assert ep.outcome == "policy_timeout" and not ep.actions
    assert time.monotonic() - started < 3
    assert evaluate("def act(o): return np.zeros(7)").outcome == "step_limit"


def test_slow_steps_share_one_policy_budget(monkeypatch):
    monkeypatch.setattr(sandbox, "POLICY_SECONDS", 0.2)
    ep = evaluate("import time\ndef act(o):\n    time.sleep(0.055)\n    return [0]*7", steps=10)
    assert ep.outcome == "policy_timeout" and 0 < len(ep.actions) < 4
    assert 0.15 < ep.policy_s < 1


def test_sensor_packaging_failure_is_an_infrastructure_error(monkeypatch):
    def broken(*_):
        raise ValueError("Invalid sensor format")

    monkeypatch.setattr(protocol, "encode", broken)
    with pytest.raises(EvaluationError):
        evaluate("def act(o): return [0]*7")


@pytest.mark.parametrize("value", [float("inf"), float("nan"), -3.0])
def test_parent_revalidates_wire_actions(value):
    reply = protocol.RESPONSE.pack(protocol.OK, *([value] * 7))
    ep = evaluate(f"import os\ndef act(obs):\n    os.write(1, {reply!r})\n    os._exit(0)")
    assert ep.outcome == "invalid_action" and not ep.actions


def test_unexpected_bytes_and_prints_are_never_interpreted_as_code(capsys):
    source = """
import os
def act(obs):
    print("candidate-output", flush=True)
    os.write(1, b'not an action' * 8)
    os._exit(0)
"""
    ep = evaluate(source)
    assert ep.outcome == "policy_error" and not ep.actions
    assert "candidate-output" not in str(capsys.readouterr())


def test_worker_is_required_even_for_load_errors(monkeypatch):
    with monkeypatch.context() as context:
        context.setattr(sandbox.shutil, "which", lambda *args, **kwargs: None)
        with pytest.raises(sandbox.SandboxUnavailable, match="Bubblewrap"):
            evaluate("bad syntax")
    monkeypatch.setattr(sandbox, "_command", lambda *_: ["/usr/bin/false"])
    with pytest.raises(sandbox.SandboxUnavailable, match="startup"):
        evaluate("bad syntax")


def test_size_limits_applied_before_execution(tmp_path):
    path = tmp_path / "huge.py"
    path.write_bytes(b"#" * (protocol.MAX_SOURCE + 1))
    with pytest.raises(ValueError, match="64 KiB"):
        sandbox.load_source(path)
    with pytest.raises(ValueError, match="64 KiB"):
        evaluate(path.read_text())


def test_cli_saves_only_identity_and_safe_results_and_replays_prefix(tmp_path, monkeypatch, capsys):
    path = tmp_path / "private-name.py"
    path.write_text("""
n = 0
def act(obs):
    global n
    n += 1
    print("do-not-log")
    if n > 1:
        raise RuntimeError("sensitive exception")
    return robot.gripper(robot.OPEN)
""")
    output = tmp_path / "run"
    meta = {"settings": simulator.settings(True)}
    env = Environment()
    monkeypatch.setattr(env, "close", lambda: None, raising=False)
    monkeypatch.setattr(simulator, "make_env", lambda *_: env)
    monkeypatch.setattr(simulator, "metadata", lambda *_: meta)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluator",
            "run",
            "--tasks",
            "StackCube-v1",
            "--physics-only",
            "--seeds",
            "9",
            "--candidate",
            str(path),
            "--output",
            str(output),
        ],
    )
    cli.main()
    summary = json.loads((output / "summary.json").read_text())
    assert summary["policy"] == sandbox.identifier(path.read_bytes())
    assert summary["worker_limits"] == sandbox.LIMITS
    assert summary["tasks"]["StackCube-v1"]["outcomes"] == {"policy_error": 1}
    ep, _ = recording.read(output / "StackCube-v1/9.json")
    assert ep.error_type == "CandidateException" and len(ep.actions) == 1
    monkeypatch.setattr(sys, "argv", ["evaluator", "replay", str(output)])
    monkeypatch.setattr(sandbox, "_command", lambda *_: pytest.fail("worker used on replay"))
    cli.main()
    logs = "".join(p.read_text() for p in Path(output).rglob("*.json")) + str(capsys.readouterr())
    for private in (path.name, "do-not-log", "sensitive exception", "def act"):
        assert private not in logs
