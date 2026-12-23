"""Independent window logic and controller hashes are tested on synthetic inputs."""

import random

import pytest

from discovery import program
from evaluator import sandbox
from intent import markers
from retention import check


def test_independent_gap_window():
    rng = random.Random(13751)
    for i in range(600):
        n = rng.randrange(100)
        sign = [rng.choice([-1, -1, 0, 0, 0, 0, 0, 1]) for _ in range(n)]
        gap = (
            [rng.choice([0, 5, 6, 6, 6, 7, 9, 10, 75, 80]) for _ in sign]
            if i % 2
            else [min(82, max(1, 37 + int(rng.gauss(0, 1.3)))) for _ in sign]
        )
        z = [rng.randrange(150) for _ in sign]
        actual = check.observe(
            [[0] * 6 + [v] for v in sign],
            [[0] * 4] + [[0, 0, h, g] for h, g in zip(z, gap, strict=True)],
        )
        trusted = markers.detect(sign, z, gap)
        assert actual == tuple(trusted[k] for k in ("close", "rise", "hold"))


def test_binding_and_tamper_resistance():
    text = "```python\ndef act(obs):return [V/10]*7\n```"
    for v in range(3):
        assert check.controller(text, v) == sandbox.identifier(program.bind(text, v))
    with pytest.raises(ValueError, match="checksum"):
        check.signed(b'{"checksum":"wrong","slots":60}')


def test_published_results_if_available():
    if (check.HERE / "results/journal.json").exists():
        data = check.verify()
        assert data["usage"]["reservations"] == 60
        assert data["primary"]["n"] == 1280
        assert 10 <= data["different_pairs"] <= 30


def test_raw_repeat_binds_the_original_and_separates_clock_from_motion():
    before = {
        "actions": [[1], [2]],
        "state_hashes": ["reset", "a", "b"],
        "outcome": "truncated",
        "milestones": {"lifted": 1},
        "seed": 11,
        "task": "peg",
        "layout_hash": "layout",
        "reset_sensor_hash": "image",
        "elapsed_s": 1.5,
        "policy_s": 0.1,
    }
    source = {
        "episode": before,
        "notes": {"status": "matched"},
        "capture": {"rounded_channels": 1},
        "success": False,
        "policy": "candidate",
    }
    delta = {"elapsed_s": 1.6, "policy_s": 0.11, "capture": {"rounded_channels": 0}}
    measured = dict(before, elapsed_s=1.6, policy_s=0.11)
    rerun = dict(source, capture=delta["capture"], episode=measured, notes=None)
    delta["digest"] = check.digest(rerun)
    report = {
        "match": "True",
        "repeat_digest": delta["digest"],
        "repeat_outcome": "truncated",
        "repeat_steps": "2",
        "first_action_difference": "",
        "first_state_difference": "",
        "commands": "same_commands",
        "same_prefix_states": "True",
        "same_success": "True",
        "repeat_success": "False",
        "repeat_milestones": "lifted=1",
        "rounded_channels": "0",
        "seconds": "1.6",
    }
    check.rebuild_repeat(source, delta, report)
    assert source["notes"] and source["episode"]["elapsed_s"] == 1.5
    with pytest.raises(ValueError, match="repeat reconstruction"):
        check.rebuild_repeat(source, dict(delta, policy_s=0.12), report)
    with pytest.raises(ValueError, match="repeat reconstruction"):
        check.rebuild_repeat(source, dict(delta, new=rerun), report)
    with pytest.raises(ValueError, match="repeat times"):
        check.rebuild_repeat(source, dict(delta, elapsed_s=-1), report)

    shortened = dict(measured, actions=[[1]], state_hashes=["reset", "a"], outcome="policy_error")
    changed = dict(rerun, episode=shortened)
    delta.update(new=changed, digest=check.digest(changed))
    report.update(
        match="False",
        repeat_digest=delta["digest"],
        repeat_steps="1",
        repeat_outcome="policy_error",
        first_action_difference="1",
        first_state_difference="2",
        commands="length_only",
    )
    check.rebuild_repeat(source, delta, report)
    with pytest.raises(ValueError, match="raw policy comparison"):
        check.rebuild_repeat(source, delta, dict(report, commands="command_change"))
    moved = dict(changed, episode=dict(shortened, seed=13))
    with pytest.raises(ValueError, match="same start"):
        check.rebuild_repeat(source, dict(delta, new=moved, digest=check.digest(moved)), report)
    changed["episode"] = dict(measured, actions=[[1], [3]], state_hashes=["reset", "a", "c"])
    delta["digest"] = check.digest(changed)
    report.update(
        repeat_digest=delta["digest"],
        repeat_steps="2",
        repeat_outcome="truncated",
        same_prefix_states="False",
        commands="command_change",
    )
    check.rebuild_repeat(source, delta, report)
