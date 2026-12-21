"""Count every successful D2 record once, regardless of split or arm."""

import pytest

from lessons import settling
from tests.test_lesson_replay import example


def test_stability_covers_shared_assembly_wins_only():
    def win(n, stage, arm):
        return example(
            n,
            stage,
            task="assembly",
            version="assembly-prefix-02.0",
            outcome="success",
            assignment=arm,
        )

    rows = [
        example(1, "prefix", outcome="success"),
        example(2, "validation", task="assembly"),
        win(3, "prefix", "assembly-prefix-02.0"),
        win(4, "test", "lesson"),
        win(4, "test", "report"),
    ]
    first, last = settling.cases(rows)
    assert first["stage"] == "prefix" and first["commands"] == 10
    assert last["assignments"] == ["lesson", "report"]
    with pytest.raises(ValueError, match="distinct use"):
        settling.cases(rows + [rows[-1]])
    with pytest.raises(ValueError, match="same successful"):
        settling.cases(rows[:-1] + [{**rows[-1], "seed": 333}])
