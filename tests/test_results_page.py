"""Verify the comparison shown in the public README, CSV and offline reader."""

import csv
import io
import re

import pytest

from scripts import results as report


def test_events_keep_the_original_denominator_and_time_zero():
    assert report.events({"outcome": "truncated", "milestones": "near=0 lifted=2"}) == {
        "near",
        "lifted",
    }
    assert report.events({"outcome": "policy_error", "milestones": ""}) == set()
    before = {
        "outcome": "truncated",
        "success": "0",
        "step_first_piece_assembled": "0",
        "step_lost_insert": "",
    }
    assert report.events(before) == {"first_piece_assembled", "kept"}
    assert "kept" not in report.events({**before, "step_lost_insert": "7"})
    assert "kept" not in report.events(
        {"outcome": "success", "milestones": "first_piece_assembled=2 lost_insert=7"}
    )
    with pytest.raises(ValueError, match="native success mismatch"):
        report.events({**before, "success": "1"})
    with pytest.raises(ValueError, match="unexpected"):
        report.events({**before, "outcome": "invalid"})


def trial(arm, **overrides):
    return {
        "stage": "test",
        "task": "peg",
        "index": "1",
        "arm": arm,
        "unit": "one",
        "seed": "7",
        "layout": "layout-one",
        "reset": "reset-one",
        "outcome": "truncated",
        **overrides,
    }


def test_pairing_excludes_training_and_shared_controls():
    rows = [
        trial("standard"),
        trial("paired", outcome="success"),
        trial("standard", outcome="success", unit="two"),
        trial("paired", outcome="success", unit="two"),
        trial("paired", stage="validation"),
        trial("anchor", outcome="success"),
    ]
    assert report.counts(list(report.paired(rows, "contrast")), "success") == {
        "a": 1,
        "b": 2,
        "both": 1,
        "only_a": 0,
        "only_b": 1,
        "neither": 0,
    }


@pytest.mark.parametrize(
    ("right", "message"),
    [
        (trial("standard"), "duplicate"),
        (trial("paired", unit="two"), "incomplete"),
        (trial("paired", index="129"), "outside test panel"),
        (trial("paired", seed=""), "invalid seed"),
        (trial("paired", seed="8"), "mismatched seed"),
        (trial("paired", reset="other"), "mismatched reset"),
        (trial("paired", layout="other"), "mismatched layout"),
        (trial("paired", layout=""), "mismatched layout"),
    ],
)
def test_incompatible_assignments_are_rejected(right, message):
    with pytest.raises(ValueError, match=message):
        list(report.paired([trial("standard"), right], "contrast"))


def test_summary_matches_published_journals_and_the_two_introductions():
    data = report.update(check=True)
    records = list(csv.DictReader(io.StringIO(report.csv_table(data))))
    assert len(records) == 66
    assert sum(p["calls"] for p in data["pilots"].values()) == 300
    for row in records:
        both = int(row["both"])
        assert int(row["a"]) == both + int(row["only_a"])
        assert int(row["b"]) == both + int(row["only_b"])
        assert int(row["n_per_arm"]) == sum(
            int(row[key]) for key in ("only_a", "both", "only_b", "neither")
        )
    primary = [r for r in records if r["task"] == "all" and r["metric"] == "success"]
    assert [r["pilot"] for r in primary] == list(report.ARMS)
    assert [int(r["layouts"]) for r in primary] == [512, 256, 256, 1280, 1280]
    expected = [[(int(r[arm]), int(r["n_per_arm"])) for arm in ("a", "b")] for r in primary]
    for file in ("README.md", "docs/RESULTS_RU.md"):
        table = (report.ROOT / file).read_text(encoding="utf-8")
        rows = [line for line in table.splitlines() if re.match(r"^\| \[[1-5]\. ", line)]
        scores = [
            [(int(a), int(b)) for a, b in re.findall(r"\*\*(\d+)/(\d+)\*\*", s.replace(" ", ""))]
            for s in rows
        ]
        assert scores == expected, file
    assert data["reference"] == {"n": 2048, "previous": 1951, "success": 1982}
    assembly = data["pilots"]["contrast"]["tasks"]["assembly"]
    assert assembly["n"] == 640
    assert assembly["metrics"]["first_piece_assembled"] == {
        "a": 77,
        "b": 254,
        "both": 71,
        "only_a": 6,
        "only_b": 183,
        "neither": 380,
    }
    assert assembly["metrics"]["kept"]["b"] == 117
