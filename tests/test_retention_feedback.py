"""Read the actual next inputs and distinguish absent samples from equal measurements."""

import pytest

from retention import feedback, repack


def test_examples_are_local_to_the_section_and_start():
    prefix = (
        'request\n\nLocal experiments\n[{"versions":[{"id":"D.1","H":"11","results":"MM",'
        '"own":"?0","times":[[null,null,null],[4,6,9]]}]}]\n\nOther task\n{}'
    )
    section = '\n\nExamples\n{"D.1":{"1":{"hand":[[5,42]],"steps":12}}}'
    source = '\n\nSource C\n\nExamples\n{"D.1":{"2":{"steps":5}}}\n\nRecommended parent\nC.0'
    missing = feedback.extract(prefix + source)
    assert missing[1] == {}
    packet = feedback.extract(prefix + section + source)
    a, b = [feedback.shown(packet, "D.1", i) for i in [1, 2]]
    assert a["hand"] == [[5, 42]] and "hand" not in b
    difference = feedback.contrast(a, b)
    assert difference["times_different"] == 1
    assert difference["H_paired"] and difference["H_different"] == 0
    assert not difference["own_paired"] and difference["own_different"] is None
    assert difference["hand_paired"] == 0 and difference["hand_different"] is None
    assert feedback.contrast(dict(a, own="1"), b)["own_different"] == 1
    assert feedback.contrast(a, a)["hand_different"] == 0
    with pytest.raises(ValueError, match="local archive"):
        feedback.extract(prefix + section.replace("D.1", "X") + source)


def test_replace_does_not_change_other_programs_or_last_line():
    body = {
        "messages": [
            {"content": "invariant"},
            {"content": "P\n\nExamples\n{}\n\nSource C\ncode\n\nRecommended parent\nC.0"},
        ]
    }
    swapped = repack.replace(body, {"D.1": {"2": {"steps": 3}}})
    assert body["messages"][1]["content"].startswith("P\n\nExamples\n{}")
    assert swapped["messages"][1]["content"] == (
        'P\n\nExamples\n{"D.1":{"2":{"steps":3}}}\n\nSource C\ncode\n\nRecommended parent\nC.0'
    )


def test_order_uses_h_only_in_the_second_rule_and_never_uses_private_events():
    parents = {"C.0": "A.0", "D.0": "B.0"}
    cards = {v: {"results": "MMEEMM", "H": "000011"} for v in ("A.0", "B.0", "C.0", "D.0")}
    first = list(repack.priority("u", 1, "paired", cards, parents))
    altered = {v: dict(card, H="111100", true_pose=[12], lifted=True) for v, card in cards.items()}
    assert first == list(repack.priority("u", 1, "paired", altered, parents))
    second = list(repack.priority("u", 1, "paired_h", cards, parents))
    assert set(first) == set(second) and len(first) == 8
    assert [c for _, c, _ in second] == ["C.0", "D.0"] * 4
    assert [i >= 4 for _, _, i in second] == [True] * 4 + [False] * 4
    assert {i for _, _, i in second} == {0, 1, 4, 5}


def test_only_complete_pairs_can_be_added_and_shared_examples_count_once():
    choices = [("A", "B", 0), ("A", "B", 1), ("A", "C", 1)]
    values = {
        "steps": 2,
        "hand": [[0], [1], [2], [3], [4], [5]],
        "readings": [[5]] * 6,
        "private": -1,
    }
    pair = repack.sample(values)
    assert pair == {"steps": 2, "hand": [[0], [1], [2], [4], [5]], "readings": [[5]] * 4}
    pool = {k: [pair, pair] for k in "ABC"}
    assert not repack.choose(choices, pool, 1, lambda x: True)
    accepted = repack.choose(choices, pool, 3, lambda x: "1" not in x["A"])
    assert accepted == {v: {"2": pair} for v in "ABC"}
    pool["B"] = [{}, {}]
    assert not repack.choose(choices[:2], pool, 3, lambda x: True)


def test_one_missing_sibling_only_allows_individual_pairs():
    rows = [("A.0", "D." + str(v), 0) for v in (2, 1, 0)]
    assert list(repack.blocks(rows[:-1], True)) == list(repack.blocks(rows[:-1], False))
    blocks = list(repack.blocks(rows, True))
    assert blocks[0] == (("A.0", "D.0", "D.1", "D.2"), 0)
    assert blocks[1:] == list(repack.blocks(rows, False))
    pool = {k: [{"hand": [[1, 2]]}] for k in blocks[0][0]}
    assert repack.choose(rows, pool, 4, lambda x: True, family=True) == {
        k: {"1": pool[k][0]} for k in pool
    }
    assert list(repack.choose(rows, pool, 2, lambda x: True, family=True)) == ["A.0", "D.2"]
