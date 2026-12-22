"""Intent evidence remains separate from controller admission and selection."""

import pytest

from discovery import lab, prompts
from intent import measure, messages, plan
from lessons import tokens
from search import logs
from tests.test_discovery_loop import fixture

CLAIM = "# EXPECT: close_z_mm down 8 | lower at first command"


@pytest.mark.parametrize(
    "line",
    [
        "none",
        "close_z_mm down",
        "close_z_mm down 0",
        "close_z_mm down -1",
        "close_z_mm up NaN",
        "CLOSE_STEP UP 10001",
        "close_step up 0.0001",
        "min_z_mm down 1 and more",
        "success up 1",
        "seed down 4",
    ],
)
def test_one_finite_registered_signal_only(line):
    assert measure.intention("# EXPECT: " + line) is None
    assert measure.intention(CLAIM + "\n# EXPECT: " + line) is None
    assert measure.intention("def x(): pass\n" + CLAIM) is None


def sample(z=20, result="truncated"):
    op = [0] * 6 + [1]
    cl = [0] * 6 + [-1]
    values = [op, cl, cl, op, cl, [0, 0, 0, 0, 0, 1, -1]]
    poses = [[7, 8, h, 7] for h in (33, z, 20, 19, 18, 14, 13)]
    return values, poses, result


def test_pre_command_record_and_five_steps_later():
    a, hand, result = sample()
    hand[6][-1] = 2
    assert measure.sample(a, hand, result) == {
        "close_step": 1,
        "close_x_mm": 7,
        "close_y_mm": 8,
        "close_z_mm": 20,
        "gap5_mm": 2,
        "min_z_mm": 13,
        "arm_steps": 1,
        "turn_steps": 1,
        "close_runs": 2,
    }
    assert measure.sample(a[:-1], hand[:-1], result)["gap5_mm"] is None
    assert measure.sample(a[:1], hand[:2], result)["close_step"] is None
    assert measure.sample(a[:1], hand[:2], result)["close_runs"] == 0
    assert measure.sample(a, hand, "policy_error") is None
    assert measure.sample(*measure.project(None)) is None
    assert measure.sample([], hand[:1], "policy_error") is None
    with pytest.raises(ValueError, match="public tool"):
        measure.sample(a, hand[1:], result)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ([[1, 1]], "flat"),
        ([[1, 3]], "opposite"),
        ([[1, 0]], "short"),
        ([[10, 0], [6, 0]], "met"),
        ([[10, 0], [6, 0], [99, None]], "met"),
        ([[None, 1], [1, None]], "unknown"),
    ],
)
def test_verdict_uses_mean_including_opposing_starts(raw, expected):
    claim = measure.intention("# HYPOTHESIS: move\n" + CLAIM + "\ndef act(o): pass")
    assert claim == {"metric": "close_z_mm", "direction": "down", "minimum": 8}
    assert measure.verdict(claim, raw)["verdict"] == expected


def test_paired_differences_separate_public_hand_and_commands():
    text = CLAIM + "\ndef act(o):return [V]*7"
    measurements = measure.assess(
        text,
        None,
        [
            [sample(25), sample(20), sample(12, "policy_error")],
            [sample(11), sample(18), sample(10)],
            [sample(23), sample(18), sample(12)],
        ],
    )
    item = measurements["expect"]
    assert item["verdict"] == "met" and item["n"] == 2
    assert item["pairs_v0_v1"] == [[25, 11], [20, 18], [None, 10]]
    assert measurements["commands"][1]["vs_v0"]["equal_through_first_close"] == 3
    assert measure.assess(text, None, [[sample()]])["expect"] == "no_comparison"
    raw = {
        "hand": sample()[1],
        "episode": {
            "actions": sample()[0],
            "outcome": "success",
            "milestones": {"private": 65},
            "seed": 100,
        },
        "notes": {"secret": 5},
    }
    assert measure.project(raw) == sample(result="success")


def test_reserved_parameter_identified_without_response_literals():
    result = measure.assess(
        CLAIM + "\ndef f(V):return 'hidden text'",
        "V is provided by the worker and cannot be rebound",
        [],
    )
    assert result["reserved_names"] == [{"symbol": "V", "line": 2, "kind": "parameter"}]
    assert "hidden" not in str(result)


def tokenizer_available():
    if not tokens.PATH.exists():
        pytest.skip("optional tokenizer")
    pytest.importorskip("tokenizers")


@pytest.mark.parametrize("count", (0, 1, 3))
def test_exact_lengths_and_visibility_even_after_a_rejection(count):
    tokenizer_available()
    slots = [s for _, s in lab.schedule(plan.SPEC) if s.key == "peg"]
    q = [s for s in slots if s.turn == 3]
    rows = {s.name: fixture(s) for s in slots if s.turn < 3}
    reports = logs.read(plan.SOURCE)
    source = messages.source_view(1, reports)
    first, second = rows.values()
    for slot in slots[:2]:
        body = messages.request(slot, rows, source=source)["body"]
        assert source not in str(body) and "Action audit." not in str(body)
    first["private"] = "forbidden"
    if not count:
        first["versions"] = []
    second["versions"] = second["versions"][:count]
    second["audit"] = measure.assess(
        CLAIM + "\ndef act(o):return [0]*7", "", [[sample()] * 6 for _ in range(count)]
    )
    other = messages.request(q[0], {**rows, "another": {"text": "forbidden"}}, source=source)
    inputs = {s.arm: messages.request(s, rows, source=source) for s in q}
    assert inputs[q[0].arm] == other
    assert len({req["input_estimate"] for req in inputs.values()}) == 1
    common = []
    for arm, req in inputs.items():
        assert req["input_estimate"] == tokens.count(req["body"])
        assert "forbidden" not in str(req)
        text = req["body"]["messages"][-1]["content"]
        start, tail = text.rsplit(messages.OPEN, 1)
        record, end = tail.split(messages.END)
        common.append((start, end))
        assert source in start and ("Action audit." in record) == (arm == "audit")
        assert tokens.size(record) == messages.LENGTH[count]
        assert ("pairs_v0_v1" in record) == (arm == "audit" and count == 3)
        assert prompts.bytes_used(req["body"]) <= 112 * 1024
    assert common[0] == common[1]
