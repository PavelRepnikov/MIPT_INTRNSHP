"""Training-only diversity decisions and descriptive validation readout."""

import pytest

from lessons import ties
from tests.test_lesson_report import sample


def test_four_channels_and_distance_are_measured_before_any_validation():
    assert ties.samples([[0] * 4, [1] * 4]) == tuple([[0] * 4] * 10 + [[1] * 4] * 11)
    assert ties.square([[2, 3, 4, 5]], [[2, 3, 3, 2]]) == 10
    older = sample("a", "prefix", 1, 0)
    newer = sample("b", "prefix", 2, 0)
    current = sample("c", "prefix", 3, 0)
    pulled = []

    def lookup(_, version):
        pulled.append(version["name"])
        return [[0, 0, 0, {"a.0": 6, "b.0": 5, "c.0": 0}[version["name"]]]] * 126

    choice = ties.compare([older, newer, current], "c.0", lookup)
    assert choice["status"] == "tied"
    assert choice["chosen"] == "a.0" and choice["pool"][0]["mm"] == 6
    choice = ties.compare([older, newer, current], "c.0", lambda *_: [[0] * 4] * 126)
    assert choice["chosen"] == "b.0"
    assert set(pulled) == {"a.0", "b.0", "c.0"}
    assert ties.compare([], None, None)["status"] == "empty"
    assert ties.compare([older], "a.0", None)["status"] == "alone"
    for wins, faults, status in [(1, 0, "wins"), (0, 1, "errors")]:
        candidate = sample("d", "prefix", 1, wins, faults)
        assert ties.compare([candidate], "d.0", None)["status"] == status


def test_uniform_average_includes_every_alternative_and_shared_starts():
    rows = {
        name: [{"seed": i, "outcome": "truncated", "milestones": ""} for i in range(16)]
        for name in "abc"
    }
    rows["a"][1].update(outcome="success", milestones="lifted=3")
    rows["b"][2].update(outcome="policy_error", milestones="lifted=4")
    rows["c"][2].update(outcome="success", milestones="lifted=5")
    case = {
        "task": "peg",
        "case": 1,
        "repeat": 1,
        "leader": "a",
        "pool": [{"name": "b"}, {"name": "c"}],
        "chosen": "b",
    }
    report = ties.comparison(case, rows)
    assert report["farthest"]["faults"] == 1 and report["farthest"]["wins_lost"] == 1
    assert report["uniform"]["wins_gained"] == 0.5 and report["uniform"]["lifts_gained"] == 1
    assert report["uniform"]["wins_lost"] == report["uniform"]["lifts_lost"] == 1
    rows["b"][0]["seed"] = 42
    with pytest.raises(ValueError):
        ties.comparison(case, rows)
