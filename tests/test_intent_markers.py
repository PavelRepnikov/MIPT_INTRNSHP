from random import Random

import pytest

from intent import markers


def brute(fingers, heights, gaps):
    """Enumerate all admissible intervals without persistent windows or cached minima."""
    close = rise = hold = None
    for end, cmd in enumerate(fingers):
        if cmd < 0 and close is None:
            close = end
        for start in range(end - 1):
            if heights[end] - heights[start] <= 30:
                continue
            if not any(fingers[t] < 0 and max(fingers[t : end + 1]) <= 0 for t in range(start + 1)):
                continue
            rise = rise or end + 1
            g = gaps[start : end + 1]
            if min(g) >= 5 and max(g) <= 75 and max(g) - min(g) <= 2:
                hold = hold or end + 1
    return {"close": close, "rise": rise, "hold": hold}


def test_moving_gap_windows_reproduce_exhaustive_detection():
    rng = Random(231)
    for _ in range(2600):
        n = rng.randrange(20)
        fingers = rng.choices([-0.01, -1, 0, 0.1], k=n)
        z = rng.choices([0, 20, 30, 31, 32, 90], k=n)
        center = rng.choice([5, 23, 75])
        g = [center + rng.randrange(-3, 4) for _ in z]
        assert markers.detect(fingers, z, g) == brute(fingers, z, g)


@pytest.mark.parametrize(
    "finger, z, gap, expected",
    [
        ([-1, 0, 0], [1, 1, 32], [5, 6, 7], (0, 3, 3)),
        ([-1, -1, -1], [1, 1, 31], [5, 6, 7], (0, None, None)),
        ([-1, 0, 0], [1, 32, 22], [6, 7, 7], (0, None, None)),
        ([-1, 0, 0], [1, 1, 32], [73, 74, 75], (0, 3, 3)),
        ([-1, 0, 0], [1, 1, 32], [72, 74, 75], (0, 3, None)),
        ([-1, 0, 0], [1, 1, 32], [4, 5, 6], (0, 3, None)),
        ([-1, 0, 0], [1, 1, 32], [77, 77, 77], (0, 3, None)),
        ([-1, 1, -1], [1, 1, 32], [22] * 3, (0, None, None)),
        ([0, 0, 0], [1, 1, 32], [22] * 3, (None, None, None)),
        ([1, -1, -1, 0], [20, 11, 19, 42], [60, 33, 33, 32], (1, 4, 4)),
    ],
)
def test_precise_convention(finger, z, gap, expected):
    assert tuple(markers.detect(finger, z, gap).values()) == expected


def test_measurement_skips_reset_and_has_no_privileged_inputs():
    payload = {
        "episode": {"actions": [[0] * 6 + [-1]] * 3, "outcome": "truncated"},
        "hand": [[0, 0, z, 15] for z in [0, 2, 20, 31]],
    }
    note, outcome = markers.observe(payload)
    assert note == {"status": "seen", "close": 0, "rise": None, "hold": None}
    assert outcome == "truncated"
    payload["episode"]["milestones"] = {"lifted": 1}
    assert markers.observe(payload)[0] == note
    assert markers.observe(None)[0]["status"] == "missing"
    payload["episode"]["actions"] = []
    payload["hand"] = payload["hand"][:1]
    assert markers.observe(payload)[0]["status"] == "empty"


def test_reordering_only_affects_tied_native_scores():
    def row(turn, rises, holds, wins=0, faults=0):
        statuses = ["success"] * wins + ["invalid_action"] * faults
        return markers.summarize(
            f"peg-audit-{turn:02d}.0",
            [
                {"rise": 10 if i < rises else None, "hold": 12 if i < holds else None}
                for i in range(6)
            ],
            statuses + ["step_limit"] * (6 - len(statuses)),
        )

    rows = [row(3, 2, 2), row(4, 4, 0), row(5, 6, 6, faults=1), row(6, 0, 0)]
    assert rows[2]["hold"] == 5
    assert list(markers.compare(rows).values()) == [
        "peg-audit-06.0",
        "peg-audit-04.0",
        "peg-audit-03.0",
    ]
    assert set(markers.compare([row(1, 0, 0, wins=1), *rows]).values()) == {"peg-audit-01.0"}
    assert set(markers.compare([]).values()) == {None}
