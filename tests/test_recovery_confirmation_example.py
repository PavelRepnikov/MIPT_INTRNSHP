import pytest

from recovery import movies
from recovery.confirmation import example


def test_movie_selection_is_in_order_and_deduplicates_an_early_loss():
    panels = {
        "parent": ["truncated", "success", "policy_error", "policy_error", "success"],
        "subset": ["truncated", "truncated", "truncated", "success", "truncated"],
    }
    assert example.pick(panels) == [
        {"index": 2, "reasons": ["original win", "lost win"]},
        {"index": 3, "reasons": ["original exception"]},
        {"index": 4, "reasons": ["fault to win"]},
    ]
    assert example.pick({"parent": ["success"], "subset": ["interrupted"]}) == []


def test_fixed_grid_forces_four_inputs(tmp_path):
    with pytest.raises(ValueError, match="four-program"):
        movies.align(tmp_path, "wrong.mp4", {}, [{}] * 3, False, headings=[("a", "b")] * 3)


def test_discovery_attempts_are_bound_to_the_phase_comparison():
    item = example.verify()
    before = item["programs"]["parent"]
    assert before["observed"] == 64 and before["wins"] == 1 and before["faults"] == 10
    assert [r["index"] for r in item["examples"]] == [6, 9]
    small = item["programs"]["subset"]
    assert small["continued"] == 10 and small["kept_identical"] == 1 and small["identical"] == 43
    assert item["programs"]["full"]["wins"] == 1 and item["programs"]["other"]["lost"] == 1
