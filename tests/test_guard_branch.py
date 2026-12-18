from types import SimpleNamespace

import numpy as np
import pytest

from guard import branch, common
from search import program


@pytest.mark.parametrize(
    "first,role",
    [
        ({"target": object()}, "original"),
        ({"target": 0}, "original"),
        (None, "changed"),
        ({"target": None}, "changed"),
        ({}, "changed"),
    ],
)
def test_trusted_switch_samples_once_and_never_switches_during_retries(first, role):
    calls = []

    def estimate(obs, task):
        calls.append((obs, task))
        assert len(calls) == 1
        return first

    def function(label):
        def step(obs, mem, tick, cycle):
            return (label, tick, cycle), tick == 1

        return step

    env = {
        "np": np,
        "robot": SimpleNamespace(landmarks=estimate),
        "perceive": function("original"),
        "_when_missing": function("changed"),
        **{k: function(k) for k in ("grasp", "transport", "place")},
    }
    # Only the trusted driver + test doubles. Never execute generated source in a test process.
    exec(branch.DRIVER, env)  # noqa: S102 - the fixed driver only
    actual = [env["act"](i) for i in range(24)]
    assert calls == [(0, "peg")]
    assert actual == [
        (phase, tick, cycle)
        for cycle in range(3)
        for phase in (role, "grasp", "transport", "place")
        for tick in range(2)
    ]


def candidate(i=0):
    return program.validate(
        "\n".join(
            f"def {name}(obs, mem, tick, cycle):\n    return ([{i if name == 'perceive' else 0}]*7, True)"
            for name in ("perceive", "grasp", "transport", "place")
        )
    )


def test_combination_revalidates_anchor_and_keeps_each_existing_function_byte():
    original, changed = candidate(), candidate(1)
    reply = branch.definition(changed).decode()
    validated = branch.proposal(original.source, "# ignored\n" + reply + "\n# outside")
    assert validated.source == changed.source
    wrapped = branch.restrict(original.source, validated)
    assert wrapped.startswith(reply.encode())
    assert wrapped.endswith(program.definitions(original.source) + branch.DRIVER)
    assert wrapped.count(b"def perceive(") == 2
    for name in ("grasp", "transport", "place"):
        assert wrapped.count(branch.definition(original, name)) == 1
    assert b"# ignored" not in wrapped
    assert b"# outside" not in wrapped


@pytest.mark.parametrize(
    "extra",
    [
        "\ndef place(obs, mem, tick, cycle):\n    pass",
        "\nprint(0)",
        "\nimport os",
        "\n@dec\ndef more(): pass",
        "\n#" + ("x" * 19000),
    ],
)
def test_bad_proposal_never_reaches_combined_source(extra):
    with pytest.raises(ValueError):
        branch.proposal(candidate().source, branch.definition(candidate(2)).decode() + extra)


def test_reject_other_phase_change_and_unchanged_reply(monkeypatch):
    parent = candidate()
    with pytest.raises(ValueError):
        branch.proposal(parent.source, branch.definition(parent).decode())
    edited = program.validate(
        program.definitions(candidate(1).source).decode().replace("[0]*7", "[2]*7", 1)
    )
    with pytest.raises(ValueError):
        branch.restrict(parent.source, edited)
    monkeypatch.setattr(branch, "MAX_SOURCE", 15)
    with pytest.raises(ValueError, match="worker limit"):
        branch.restrict(parent.source, candidate(1))


def test_draws_are_independent_of_previous_sets_iteration_order():
    used = {1, 2, 3}
    a = common.draw(73, 5, used)
    assert used == {1, 2, 3} and common.draw(73, 5, sorted(used, reverse=True)) == a
    assert common.draw(73, 4, used.union(a[:1])) == a[1:]


@pytest.mark.sim
def test_real_public_observation_routes_sandboxed_policies_on_archived_starts(tmp_path):
    from evaluator import simulator as sim
    from recovery import panels
    from search import evaluation
    from search.resets import MatchedStarts

    # These are old allocation programs and rehearsal starts. No assessment data.
    videos = common.PROJECT / "quartet/videos"
    parent = (videos / "wrist.py.txt").read_bytes()
    source = program.validate(program.definitions((videos / "fresh.py.txt").read_bytes()).decode())
    edited = branch.proposal(parent, branch.definition(source).decode())
    guarded = branch.restrict(parent, edited)
    env = MatchedStarts(sim.make_env(sim.PEG, False), tmp_path)
    try:
        for seed, visible in [(620971819, True), (1083115852, False)]:
            actual = evaluation.evaluate(env, guarded, seed)["episode"]
            assert (
                panels.frame(tmp_path / "starts" / f"{seed}.bin")["available"]["target"] is visible
            )
            reference = evaluation.evaluate(env, parent if visible else edited.source, seed)[
                "episode"
            ]
            assert actual["actions"]
            for field in ("actions", "state_hashes", "outcome", "reset_sensor_hash"):
                assert actual[field] == reference[field]
    finally:
        env.close()
