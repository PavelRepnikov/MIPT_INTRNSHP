"""Verify event timing, truncation and the fixed exploratory comparison."""

import pytest

from contrast import windows


def observation(t=5, n=16):
    trial = {
        "unit": windows.SOURCE[0],
        "version": windows.SOURCE[1],
        "fault": "0",
        "steps": str(n),
        "stage": "fork",
        "index": "1",
        "record": "x",
        "effect": "1",
        "effect_at": str(t),
        "run_at": "0",
        "grasp": "0",
        "lift": "0",
        "second_lift": "1",
    }
    item = {
        "episode": {"actions": [[float(i % 3 - 1)] for i in range(n)]},
        "hand": [[0, 0, i, 20 if i < t + 10 else 4] for i in range(n + 1)],
    }
    return trial, item


def test_observation_before_command_zero_and_final_observation_have_different_indices():
    t, item = observation(t=2, n=4)
    values = windows.capture(t, item)
    rows = list(windows.windows([t], {"x": values}))
    assert [r["offset"] for r in rows] == [-2, -1, 0, 1, 2]
    assert [r["next_grip_sign"] for r in rows] == [-1, 0, 1, -1, None]
    assert all(not r["complete"] for r in rows)
    d = windows.delay(t, values)
    assert not d["matches"] and d["gap_after_10_mm"] is None
    t["effect_at"] = "0"
    with pytest.raises(ValueError, match="later report"):
        windows.capture(t, item)


def test_later_positive_requires_a_full_window_for_the_grip_prediction():
    t, item = observation(n=15)
    values = windows.capture(t, item)
    assert windows.delay(t, values)["matches"] == 1
    assert not windows.delay(dict(t, lift="1"), values)["matches"]
    assert not windows.delay(dict(t, fault="1"), values)["matches"]
    assert not windows.delay(dict(t, effect_at=""), {})["matches"]
    values[15][1] = 5
    assert windows.delay(t, values)["matches"] == 0


def test_archived_table_keeps_missing_signals_and_rejects_an_extra_row(tmp_path):
    t, item = observation()
    trials = []
    for p, n in [("fork", 6), ("validation", 12)]:
        for i in range(n):
            key = p + str(i)
            trials.append(
                dict(
                    t,
                    stage=p,
                    index=str(i + 1),
                    record=key,
                    effect_at="5" if i == 0 else "",
                    effect="1" if i == 0 else "",
                )
            )
    data = {s + "0": windows.capture(t, item) for s in ("fork", "validation")}
    rows, _ = windows.audit(tmp_path, trials, data=data, save=True)
    assert sum(r["matches"] for r in rows) == 2
    assert windows.audit(tmp_path, trials) == (rows, data)
    with (tmp_path / "hand_windows.csv").open("a") as f:
        f.write((tmp_path / "hand_windows.csv").read_text().splitlines()[-1] + "\n")
    with pytest.raises(ValueError, match="same hand_windows"):
        windows.audit(tmp_path, trials)
