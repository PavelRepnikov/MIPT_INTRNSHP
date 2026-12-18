from types import SimpleNamespace

import pytest

from recovery.transfer import motion


def fake(policy, steps):
    def trials():
        for i, n in enumerate(steps, 1):
            if n is None:
                yield None, i, "interrupted", None
            else:
                episode = {
                    "seed": i,
                    "outcome": "success",
                    "actions": [n],
                    "state_hashes": ["a", "b"],
                }
                yield None, i, "success", {"episode": episode, "policy": policy}

    return SimpleNamespace(
        policy=policy,
        arm=policy,
        scenes=tuple(range(1, len(steps) + 1)),
        outcomes=tuple(x for _, _, x, _ in trials()),
        trials=trials,
    )


def test_different_sources_and_same_motions_are_counted_separately():
    p = fake("p", [1, 2])
    a, b, c = fake("a", [2, 2]), fake("b", [2, 2]), fake("c", [2, None])
    result = motion.compare(p, [p, a, b, b, c])
    assert result["distinct_changes"] == 3
    assert result["complete_changes"] == 2
    assert result["distinct_complete_motions"] == 1
    assert result["policies"]["a"]["retained"] == 2
    assert result["policies"]["a"]["same_win_motion"] == 1
    assert result["policies"]["c"]["panel_digest"] is None
    assert result["policies"]["c"]["pairs"] == 1
    assert motion.compare(p, [p])["distinct_changes"] == 0


def test_identical_outcomes_are_insufficient_for_a_motion_match():
    a, b = fake("p", [1, 2]), fake("q", [1, 2])

    def changed():
        for path, seed, outcome, row in a.trials():
            row["policy"] = "q"
            row["episode"]["state_hashes"][1] = "different"
            yield path, seed, outcome, row

    b.trials = changed
    assert motion.compare(a, [b])["policies"]["q"]["identical"] == 0
    b.scenes = (2, 1)
    with pytest.raises(ValueError, match="panel"):
        motion.compare(a, [b])
