import json

import pytest

from lessons import feedback


def action(x=0.0, g=1.0, yaw=0.0):
    return [x, 0, 0, 0, 0, yaw, g]


def test_empty_different_from_finger_only_and_tiny_commands():
    (readings,) = feedback.summarize(
        [[None, [], [action(g=-1)], [action(1e-8), action(yaw=1)], [action()]]]
    )
    assert (readings["nonempty"], readings["empty"], readings["missing"]) == (3, 1, 1)
    assert (readings["zero_arm"], readings["zero_rotation"]) == (2, 2)
    assert (readings["arm_steps"], readings["rotation_steps"]) == (2, 1)
    assert readings["starts_with_close"] == 1
    for invalid in ([[0] * 6], [action(float("inf"))]):
        with pytest.raises(ValueError):
            feedback.observe(invalid)


def test_close_prefix_is_stricter_than_change_tolerance():
    a, b = [action(), action(g=-1)], [action(x=1e-9), action(g=-1)]
    variants = [[a, a, a, a, None, []], [b, a + [action()], [action(x=3), action(g=-1)], [], a, []]]
    values = feedback.summarize(variants)
    assert values[1]["vs_v0"] == {
        "changed": 1,
        "length_only": 2,
        "same": 2,
        "unavailable": 1,
        "both_close": 3,
        "equal_through_first_close": 1,
    }
    with pytest.raises(ValueError):
        feedback.summarize([variants[0], variants[1][:-1]])


def test_prospective_packet_excludes_source_text_and_untrusted_fault_message():
    source = "def helper(V):\n    return 'hidden literal'\n"
    msg = feedback.packet(source, "V is provided by the worker and cannot be rebound", [])
    assert msg["reserved_names"][0]["kind"] == "parameter"
    note = feedback.render(msg)
    assert "hidden literal" not in note and "helper" not in note
    assert feedback.packet(source, "hidden evaluator info", [])["reserved_names"] == []
    admitted = feedback.packet(
        "def unused(): return 1\ndef act(o): return 'literal'",
        None,
        [[[action()]] * 6 for _ in range(3)],
    )
    assert admitted["top_level_helper_lines_without_name_reads"] == [1]
    result = feedback.render(admitted)
    assert "literal" not in result and "unused" not in result
    assert json.loads(result.splitlines()[1]) == admitted
    assert len(result.encode()) <= 2048
