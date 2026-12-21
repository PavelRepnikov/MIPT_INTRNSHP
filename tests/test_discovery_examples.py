"""Training examples must keep the actual leader and current version on matched starts."""

import pytest

from discovery import examples, movies


def test_second_close_requires_opening_or_a_neutral_action():
    assert movies.closures([]) == []
    assert movies.closures([[g] for g in [-1, -1, 1, 1, -1, 0, -1]]) == [0, 4, 6]


def comparison(key="kits"):
    earlier = f"{key}-prefix-02.0"
    later = f"{key}-prefix-03"
    rows = {later: {"leader": earlier, "versions": [{"name": later + ".0"}]}}
    trials = []
    for name in (earlier, later + ".0"):
        for i in range(6):
            trials.append(
                {
                    "stage": "prefix",
                    "task": key,
                    "version": name,
                    "index": str(i),
                    "seed": str(70 + i),
                    "steps": "100",
                    "outcome": "truncated",
                    "motion_sha256": name,
                    "milestones": "near=1",
                    "record": name + str(i),
                }
            )
    return rows, trials


def test_examples_choose_first_new_success_for_the_correct_leader_and_index(monkeypatch):
    rows, trials = comparison()
    trials[6]["milestones"] = "lifted=1"
    trials[8]["outcome"] = "success"
    trials[10]["outcome"] = "success"
    monkeypatch.setattr(examples, "load", lambda: trials)
    pairs = list(movies.spec("kits", rows, None, True))
    assert pairs == [
        ("leader", 2, "win", "prefix", "kits-prefix-02.0", "truncated", "kits-prefix-02.02"),
        ("revision", 2, "win", "prefix", "kits-prefix-03.0", "success", "kits-prefix-03.02"),
    ]
    trials[8]["steps"] = "0"
    assert examples.choose("kits", rows, trials)[2]["index"] == "4"
    trials[10]["stage"] = "test"
    trials.append({**trials[10], "stage": "prefix", "outcome": "truncated"})
    assert examples.choose("kits", rows, trials)[0] == "lift"


def test_first_peg_transition_and_no_motion():
    rows, trials = comparison("peg")
    trials[9]["outcome"] = "success"
    pair = examples.choose("peg", rows, trials)
    assert pair == ("counter", trials[0], trials[6])
    for trial in trials:
        trial["motion_sha256"] = "always the same"
    assert examples.choose("peg", rows, trials) is None
    trials[6]["seed"] = "5"
    with pytest.raises(ValueError, match="pairing"):
        examples.choose("peg", rows, trials)


def test_ties_prefer_recovered_execution_and_ignore_unrelated_events():
    rows, trials = comparison("hang")
    trials[8]["milestones"] = "tool_lifted=8"
    trials[3]["outcome"] = "policy_error"
    assert examples.choose("hang", rows, trials) == ("runs", trials[3], trials[9])
    trials[8]["milestones"] += " frame_lifted=7"
    assert examples.choose("hang", rows, trials) == ("lift", trials[2], trials[8])
