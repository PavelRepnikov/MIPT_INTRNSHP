"""The offline pickup verifier works from outcomes alone, independently of NumPy."""

import random

import pytest

from joint import check
from joint.grip import search


def trial(rng, n, slot):
    marks = "".join(rng.choices("WE-", weights=(4, 1, 2), k=n))
    return {
        "slot": slot,
        "wins": marks.count("W"),
        "errors": marks.count("E"),
        "win_steps": 94 * marks.count("W"),
        "outcomes": marks,
        "starts": n,
        "policy": f"candidate:{slot}",
    }


def test_full_repeat_of_pairing_library_and_feature_optimization():
    rng = random.Random(22241)
    for _ in range(4):
        scenes = rng.sample(range(10000), 300)
        x = [[rng.randint(180, 620), rng.randint(550, 830)] for _ in scenes]
        marks = trial(rng, len(scenes), 0)["outcomes"]
        matched = check.grip_pairs(scenes, x, marks)
        assert matched == search.pairs(scenes, x, marks)
        features = [x[scenes.index(s)] for s in matched]
        screen = [trial(rng, len(features), slot) for slot in range(search.SLOTS)]
        library = check.grip_library(screen, features)
        assert library == search.library(screen, search.upper(features))
        rows = [trial(rng, len(scenes), slot) for slot in library]
        assert check.grip_fit(x, rows) == search.fit(x, rows)


def test_matching_counts_cannot_hide_a_changed_episode_or_an_unused_trial():
    row = trial(random.Random(883), 3, 0)
    row.update(outcomes="-WW", wins=2, win_steps=188, errors=0)
    cases = [(row, [1, 2, 3])]
    recorded = {(s, row["policy"]): (c, 94) for s, c in enumerate("-WW", 1)}
    check.grip_attempts({"executions": 3}, cases, recorded)
    with pytest.raises(ValueError, match="distinct pickup"):
        check.grip_attempts({"executions": 4}, cases, recorded)
    recorded[1, row["policy"]] = ("W", 94)
    recorded[2, row["policy"]] = ("-", 94)
    with pytest.raises(ValueError, match="execution scores"):
        check.grip_attempts({"executions": 3}, cases, recorded)
