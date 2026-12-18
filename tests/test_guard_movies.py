from guard import movies


def test_reasons_and_order_are_preserved_while_deduplicating():
    assert movies.addresses({"recovery": 2, "protected": 3, "blocked": None, "miss": 7}, True) == [
        {"slot": 170, "index": 2, "categories": ["recovery"]},
        {"slot": 170, "index": 3, "categories": ["protected"]},
        {"slot": 170, "index": 7, "categories": ["miss"]},
    ]
    assert movies.addresses(
        {"recovery": [88, 49], "lost": None, "protected": None, "blocked": [88, 49]}, False
    ) == [{"slot": 88, "index": 49, "categories": ["recovery", "blocked"]}]
    assert movies.addresses(dict.fromkeys(["a", "b"]), False) == []


def test_each_tile_marks_early_termination_and_actual_unchanged_sources():
    error = {"steps": 12, "outcome": "policy_error", "fault": {"exception": "KeyError", "line": 35}}
    line = movies.tile(2, "focused", "parent", error, 121)
    assert "tpad=stop_mode=clone:stop=108" in line
    assert "Kept original" in line and "KeyError on line 35" in line
    assert "gte(n,12)" in line and "gt(n,12)" in line
    line = movies.tile(
        1, "open", "open1", {"steps": 0, "outcome": "invalid_action", "fault": None}, 121
    )
    assert "Invalid command" in line and "0 commands" in line
    assert "Edit on every start" in line
