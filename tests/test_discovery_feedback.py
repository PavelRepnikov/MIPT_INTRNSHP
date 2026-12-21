"""Check what reached each subsequent prompt, separately from what was recorded."""

from copy import deepcopy

import pytest

from discovery import feedback, results
from search import logs


@pytest.fixture(scope="module")
def record():
    return logs.read(results.DATA / "journal.json")


def test_count_actual_public_records_and_where_each_can_go(record):
    rows = feedback.deliveries(record)
    assert results.tabular(rows) == feedback.OUTPUT.read_bytes()
    counts = feedback.summary(rows)
    assert counts["trials"] == len(rows) == 864
    assert counts["outcome"] == counts["own"] == 720
    assert counts["details"] == counts["own_details"] == 474
    assert counts["peer"] == 72
    assert counts["peer_details"] == 12
    assert counts["peer_details_appearances"] == 60
    assert len({(r["version"], r["index"]) for r in rows}) == len(rows)
    for row in rows:
        for field in ("own", "peer"):
            recipients = set(row[field].split())
            assert set(row[field + "_details"].split()) <= recipients
            for name in recipients:
                task, arm, turn = name.split("-")
                assert int(turn) > row["turn"] and int(turn) > 2
                if field == "peer":
                    assert arm == "transfer" and task != row["task"] and row["turn"] <= 5
                else:
                    assert task == row["task"] and row["arm"] in {"prefix", arm}
        assert bool(row["own"]) == (row["turn"] < 10)
    wins = [r for r in rows if r["outcome"] == "success"]
    assert len(wins) == 6 and sum(bool(r["own_details"]) for r in wins) == 5
    assert [r["version"] for r in wins if not r["own"]] == ["kits-local-10.1"]
    assert [r["version"] for r in wins if r["peer"]] == ["kits-prefix-05.1"]
    assert sum(len(r["peer_details"].split()) for r in wins) == 6
    assembled = [r for r in wins if r["task"] == "assembly"]
    assert len(assembled) == 2
    assert all(r["own_details"] == "assembly-transfer-10" for r in assembled)
    assert all(r["index"] == 3 and not r["peer"] for r in assembled)


def test_refuse_tampering_with_actual_payload_or_its_answer(record):
    name = "assembly-transfer-10"
    call = deepcopy(record["calls"][name])
    calls = {**record["calls"], name: call}
    forged = {**record, "calls": calls}
    call["response"]["request"] = "0" * 64
    with pytest.raises(ValueError, match="received a generation"):
        feedback.deliveries(forged)
    text = call["request"]["body"]["messages"][-1]
    assert '"steps":791' in text["content"]
    text["content"] = text["content"].replace('"steps":791', '"steps":790')
    call["response"]["request"] = logs.digest(call["request"])
    with pytest.raises(ValueError, match="original request"):
        feedback.deliveries(forged)
