"""Scientific tables are generated from the recorded observations, never a best repeat."""

import pytest

from lessons import check, closing, paper, replay


def test_partial_runtime_is_always_a_lower_bound():
    assert paper.duration({"active_s": 3599.99, "partial": True}) == "at least 0.99"
    assert paper.duration({"active_s": 3599.99, "partial": False}) == "1.00"
    assert paper.duration({"active_s": 3600, "partial": True}) == "at least 1.00"
    assert paper.effect(0) == "0.00"
    assert paper.effect(-0.260416666) == "-0.26"


def test_closing_table_excludes_missing_pairs_without_silently_losing_a_start():
    records = check.table(closing.OUT)
    text = paper.closing_rows(records)
    assert len(text.splitlines()) == 6
    assert "2 & Peg & H4 & 1 & 6 & 6 & 0 & $0$ & 12 & 12 & 0 & $0$" in text
    assert "3 & Assembly & F5 & 1 & 6 & 0 & 6 & $-7.5$ & 16 & 0 & 16 & $-8$" in text
    with pytest.raises(ValueError, match="closing panel"):
        paper.closing_rows(records[:-1])


def test_stability_table_reports_the_near_miss_as_measured():
    text = paper.stability_rows(check.table(replay.OUT / "settling.csv"))
    assert text.count("Test & ") == 2 and text.count("Train & ") == 1
    assert "Selection & 4 & 393 & 19" in text and "20.043" in text
    assert "Test & 16 & 359 & 20" in text and "Test & 45 & 346 & 20" in text
