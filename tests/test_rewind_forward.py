"""A forward check can use the current observation, never a saved suffix."""

from contextlib import closing
from dataclasses import asdict

import pytest

from evaluator import protocol, sandbox
from evaluator import simulator as sim
from rewind import deploy, design, direct, engine, forward, motion
from search import logs
from search.resets import MatchedStarts


def test_same_recovery_for_every_parent():
    suffixes = set()
    for parent in design.population():
        prefix = design.source(parent)
        bundle = deploy.compile_candidate(parent, motion.menu()[23])
        assert bundle.startswith(prefix)
        assert len(bundle) <= protocol.MAX_SOURCE
        suffixes.add(bundle[len(prefix) :])
    assert len(suffixes) == 1
    text = suffixes.pop().decode()
    for private in ("state_hashes", "layout_hash", "episode", "reward", "simulator", "scene_id"):
        assert private not in text


def test_entire_episode_is_bound_except_clock():
    a = {"elapsed_s": 1.0, "policy_s": 0.1, "state_hashes": ["xyz"], "actions": [[1.0]]}
    assert forward.identity(a) == forward.identity({**a, "elapsed_s": 5.0, "policy_s": 0.8})
    assert forward.identity(a) != forward.identity({**a, "state_hashes": ["abc"]})
    assert forward.identity(a) != forward.identity({**a, "actions": [[-1.0]]})


def test_direct_comparison_catches_a_changed_command_even_with_the_same_outcome(tmp_path):
    key = 2, 319086487, 22
    path = direct.run.raw(tmp_path, "search", *key)
    path.parent.mkdir(parents=True)
    ref = {"outcome": "success", "actions": [[1.0]]}
    logs.write(path, {"result": {"episode": ref}})
    row = {
        "parent": 2,
        "scene": 319086487,
        "move": 22,
        "outcome": "success",
        "steps": 1,
        "digest": forward.identity(ref),
        "policy_s": 0.1,
        "rounded_channels": 0,
    }
    assert direct.summary(tmp_path, [key], [row])["mismatches"] == []
    row["digest"] = forward.identity({**ref, "actions": [[-1.0]]})
    assert direct.summary(tmp_path, [key], [row])["mismatches"] == [list(key)]
    with pytest.raises(ValueError):
        direct.summary(tmp_path, [key], [])


def test_compare_uses_original_only_on_no_warning(tmp_path):
    original = {"outcome": "truncated", "actions": [[1.0], [1.0]]}
    fixed = {"outcome": "success", "actions": [[1.0], [-1.0]]}
    keys = [(1, 100), (1, 101)]
    for s, m, end, ep in [(100, -2, 1, original), (100, 8, 1, fixed), (101, -2, None, original)]:
        path = forward.run.raw(tmp_path, "assessment", 1, s, m)
        path.parent.mkdir(parents=True, exist_ok=True)
        logs.write(path, {"result": {"episode": ep, "end": end}})
    rows = [
        {
            "parent": 1,
            "scene": s,
            "steps": 2,
            "outcome": a["outcome"],
            "policy_s": 0.1,
            "rounded_channels": 0,
            "episode": forward.identity(a),
        }
        for s, a in [(100, fixed), (101, original)]
    ]
    assert forward.compare(tmp_path, 8, keys, rows)["mismatches"] == []
    rows[0]["episode"] = forward.identity(original)
    assert forward.compare(tmp_path, 8, keys, rows)["mismatches"] == [[1, 100]]
    with pytest.raises(ValueError):
        forward.compare(tmp_path, 8, keys, rows[:1])


@pytest.mark.sim
def test_forward_rehearsal(tmp_path):
    """One old validation episode. Code runs inside the existing evaluator sandbox."""
    parent = design.population()[0]
    with closing(sim.make_env(sim.PEG, False)) as env:
        base = engine.baseline(engine.Instrument(env, tmp_path), design.source(parent), 460240031)
        assert base["end"] == 69
        program = deploy.compile_candidate(parent, motion.menu()[31])
        live = sandbox.run_candidate(
            MatchedStarts(env, tmp_path, replay=True), program, seed=460240031
        )
        ref = engine.branch(engine.Instrument(env, tmp_path, replay=True), base, 31)
        assert forward.identity(asdict(live)) == forward.identity(ref["episode"])
