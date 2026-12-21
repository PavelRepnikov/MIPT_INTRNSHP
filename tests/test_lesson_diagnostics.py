from lessons import diagnostics


def test_localize_parameter_even_without_assignment_to_reserved_variable():
    code = "# nothing here V = 2\ndef helper(obs, V):\n    return V\n"
    points = diagnostics.explain(code, "V is provided by the worker and cannot be rebound")
    assert len(points) == 1
    assert (points[0]["line"], points[0]["kind"], points[0]["symbol"]) == (2, "parameter", "V")
    assert "signature" in points[0]["message"]
    assert diagnostics.locations("bad syntax!") == []
    assert diagnostics.locations("def helper(obs):\n    return V\n") == []
    assert diagnostics.locations("def helper(obs):\n    mem = {}\n")[0]["kind"] == "assignment"
    assert diagnostics.explain(code, "syntax on line 1") == []


def test_lexical_check_counts_references_not_mentions_or_execution():
    code = (
        "def lower(): return 0.003\n"
        "def stop(): return 0.04\n"
        "def act(obs):\n"
        "    if False: return stop()\n"
        "    return 'lower()' # lower()\n"
    )
    assert diagnostics.locations(code, helpers=True) == [{"symbol": "lower", "line": 1}]
    assert diagnostics.locations(code + "read = lower\n", helpers=True) == []


def test_same_first_close_is_not_same_motion_or_proof_of_transfer():
    def case(grip, last):
        return {
            "episode": {"actions": [[1], [grip], [last]]},
            "hand": [[0, 0, 1, 2], [5, 4, 3, 2], [2, 2, 2, 2]],
        }

    x, y = case(-1, 0), case(-1, 1)
    data = diagnostics.matched([x, y])
    assert data["same_commands_through_close"]
    assert data["first_difference"] == 2 and data["different_command"]
    assert data["closes"][0] == {"step": 1, "hand_mm": [5, 4, 3, 2]}
    assert diagnostics.matched([x, case(-0.2, 0)])["same_commands_through_close"] is False
    assert diagnostics.matched([None, y])["same_commands_through_close"] is None
    assert diagnostics.matched([case(1, 0), y])["same_commands_through_close"] is None
