"""Cross-task attribution compares only exact source windows the model could see."""

import pytest

from retention import ancestry, transfer


def test_overlapping_windows_and_duplicate_occurrences():
    src = "def move(a):\n return a[0] * a[1] + a[1] * a[2]\n"
    child = "# a\n\n" + src
    count, samples = transfer.matches(child, src + src, [])
    assert len(samples) == 1
    assert samples[0]["child"] == [3, 4]
    assert samples[0]["donor"] == [1, 2]
    assert samples[0]["tokens"] == count == len(ancestry.code(src))
    assert transfer.matches(child, src, [src]) == (0, [])
    assert transfer.matches("a = 1", "a = 1", []) == (0, [])


def test_overlapping_runs_in_different_donor_locations_are_not_summed():
    seq = [f"v{i}" for i in range(22)]
    child = " + ".join(seq)
    donor = " + ".join(seq[:14]) + "\npass\n" + " + ".join(seq[8:])
    count, samples = transfer.matches(child, donor, [])
    assert len(samples) == 2 and count == 43
    assert count < sum(s["tokens"] for s in samples)
    for local in ("pass", " + ".join(seq[6:16])):
        n, _ = transfer.matches(child, donor, [local])
        assert n == ancestry.attribution(child, {"A": local, "X": donor})[1]["X"]


def test_skip_without_full_source_and_reject_spurious_overlap():
    r = {"shown": ["X"], "cuts": ["X"]}
    card = {"text": "def f(a):\n return 1 + a + 3 + 5"}
    child = dict(card, versions=["C.0"])
    assert transfer.locate(r, {}, card, child, {"donor_overlap": ""}) is None
    r.update(cuts=[], body={"messages": [{}, {"content": "other"}]})
    with pytest.raises(ValueError, match="verbatim"):
        transfer.locate(r, {}, card, child, {"donor_overlap": "0"})
    r["body"]["messages"][1]["content"] = card["text"]
    with pytest.raises(ValueError, match="token coverage"):
        transfer.locate(r, {}, card, child, {"donor_overlap": "0"})
