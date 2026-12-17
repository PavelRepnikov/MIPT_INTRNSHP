from recovery import locations


def source(pad=""):
    return (
        'def perceive():\n    """\ndef fake():\n    """\n    pass\n'
        "def grasp():\n    pass\n"
        "def transport():\n" + pad + "    value = target[0]\n"
        "def place():\n    pass\n"
    )


def test_moved_line_in_unchanged_function_remains_the_same_site():
    first = {
        "scene": "50",
        "slot": "31",
        "pair": "1",
        "outcome": "policy_error",
        "exception": "TypeError",
        "line": "9",
    }
    other = {**first, "scene": "55", "line": "6"}
    base, text, recur = locations.original([first], [first, other], source())
    assert base["phase"] == "transport" and base["other_exceptions"] == 1
    assert text == "value = target[0]"
    delta = {
        "scene": "50",
        "before": "policy_error",
        "proposed": "policy_error",
        "continuation": "0",
    }
    result = locations.revision(
        base,
        text,
        recur,
        source("\n"),
        {"arm": "usual", "gate": "no_reduction", "changed": "place"},
        [first],
        [{**first, "line": "10"}],
        [delta],
    )
    assert not result["phase_changed"] and result["other_phases_changed"] == 1
    assert result["text_remains"] == result["same_statement_fault"] == 1


def test_new_guard_can_keep_text_without_crashing():
    item = {
        "scene": "7",
        "pair": "1",
        "slot": "21",
        "outcome": "policy_error",
        "exception": "TypeError",
        "line": "9",
    }
    base, text, recur = locations.original([item], [item], source())
    result = locations.revision(
        base,
        text,
        recur,
        source("    if target is None:\n        return\n"),
        {"arm": "context", "gate": "adopt", "changed": "transport"},
        [item],
        [{"scene": "7", "outcome": "success"}],
        [{"scene": "7", "before": "policy_error", "proposed": "success", "continuation": "1"}],
    )
    assert result["text_remains"] and result["only_faulting_phase"]
    assert result["insertions"] == result["continued"] == 1
    assert not result["same_statement_fault"]
