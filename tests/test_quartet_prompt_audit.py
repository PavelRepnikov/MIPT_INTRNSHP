import csv

import pytest

from quartet import drafting, protocol
from quartet import prompt_audit as audit
from search import population


@pytest.mark.parametrize(
    ("tokens", "group"),
    [
        ("", "missing"),
        ("3000", "up_to_3000"),
        ("3001", "3001_to_4095"),
        ("4095", "3001_to_4095"),
        ("4096", "4096"),
    ],
)
def test_length_boundaries(tokens, group):
    assert audit.length_bin(tokens) == group
    with pytest.raises(ValueError):
        audit.length_bin("4097")


def test_only_the_completion_reminder_changes():
    for idea in population.PEG_IDEAS:
        body = audit.preview(idea)
        last = body["messages"][-1]
        suffix = "\n\n" + audit.REMINDER
        assert last["role"] == "user" and last["content"].endswith(suffix)
        last["content"] = last["content"].removesuffix(suffix)
        assert body == drafting.request(idea, compact=False)
        assert body["max_tokens"] == 4096 and "3,000" not in suffix
    with pytest.raises(ValueError, match="prompt size"):
        audit.prompts(9200)


@pytest.fixture
def sample():
    with (protocol.HERE / "results/slots.csv").open(newline="") as stream:
        return [
            row
            for row in csv.DictReader(stream)
            if row["rep"] == "1" and row["arm"] == "fresh" and row["operation"] == "initialize"
        ]


def collect(rows):
    return list(audit.replies("replication", rows, 1, audit.prompts(65536)[1]))


def test_reject_wrong_but_known_prompt(sample):
    row = sample[0]
    row["request"] = next(
        k
        for k, (name, slot, _) in audit.prompts(65536)[1].items()
        if slot == 1 and name == "independent"
    )
    with pytest.raises(ValueError, match="scheduled"):
        collect(sample)


def test_one_live_reply_per_fresh_slot(sample):
    with pytest.raises(ValueError, match="duplicate provider"):
        collect([*sample, sample[0]])
    with pytest.raises(ValueError, match="coverage"):
        collect(sample[1:])
    sample[0]["origin"] = "shared"
    with pytest.raises(ValueError, match="coverage"):
        collect(sample)


def test_keep_fresh_result_and_flag_difference(sample):
    row = sample[0]
    other = dict(row, arm="wrist", job=row["job"].replace("/fresh", "/wrist"), wins="0")
    row.update(origin="shared", shared_from=other["job"])
    first, *rest = collect([other, *sample])
    assert len(rest) == 9
    assert (first["wins"], first["discovery"], first["execution_differs"]) == (2, 1, 1)
    other["output"] = "4096"
    with pytest.raises(ValueError, match="shared reply"):
        collect([other, *sample])


@pytest.mark.parametrize("status", ["duplicate", "interrupted", "invalid", "failed"])
def test_keep_missing_lengths_and_noneligible_slots(sample, status):
    sample[0].update(
        output="", status=status, wins="0", attempts="8" if status == "failed" else "0"
    )
    rows = collect(sample)
    assert rows[0]["length"] == "missing" and len(rows) == 10
    assert rows[0]["eligible"] == rows[0]["discovery"] == 0


def test_slot_ten_cannot_break_a_balanced_tie(sample):
    rows = collect(sample)
    for row in rows:
        row["discovery"] = row["wins"] = int(row["slot"] == 10)
    result = audit.summarize(rows)
    assert result["all_ten"]["discoveries"] == 1
    assert all(r["requests"] == 3 for r in result["first_nine"]["by_profile"].values())
    for pair in result["first_nine"]["paired_with_white_end"].values():
        assert pair["neither"] == pair["ties"] == 1
    with pytest.raises(ValueError, match="balanced exposure"):
        audit.summarize(rows[1:])


def test_reconstruct_archived_counts():
    summary = audit.verify(protocol.HERE)
    assert [summary[k]["all_ten"]["discoveries"] for k in audit.COHORTS] == [1, 6, 9]
    all_sets = summary["inventory"]
    assert all_sets["sets"] == 118
    assert all_sets["shared_from_another_arm"] == 219
    assert all_sets["execution_differences"] == 0
    ten = all_sets["all_ten"]
    assert (ten["requests"], ten["eligible"], ten["discoveries"], ten["winning_trials"]) == (
        1180,
        902,
        16,
        20,
    )
    assert ten["sets_with_discovery"] == 15
    assert [v["discoveries"] for v in ten["by_length"].values()] == [4, 12, 0, 0]
    nine = all_sets["first_nine"]
    assert [v["discoveries"] for v in nine["by_profile"].values()] == [2, 13, 0]
    assert nine["paired_with_white_end"]["balanced"] == {
        "white_only": 12,
        "other_only": 1,
        "both": 1,
        "neither": 104,
        "ties": 105,
    }
