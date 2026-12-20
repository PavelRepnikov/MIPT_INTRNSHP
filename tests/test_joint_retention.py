"""Replay-only grip checks use the observation immediately before a command."""

import csv
from statistics import median
from types import SimpleNamespace

import numpy as np
import pytest

from joint.pace import retention
from search import logs


def test_published_tilt_diagnostic_uses_the_same_layouts_and_five_checkpoints():
    root = retention.d.HERE
    with (root / "results/test.csv").open() as f, retention.OUT.open() as g:
        rows = list(zip(csv.DictReader(f), csv.DictReader(g), strict=True))
    for t, r in rows:
        assert all(t[k] == r[k] for k in ("layout", "seed", "target"))
        assert t["target"] == "0" or t["wrist_fit"] == r["fit_74"]
        assert t["learned_same_through_81"] == "1"
    lost = [r for t, r in rows if t["learned_category"] == "no_entry" and t["wrist_fit"] == "0"]
    won = [r for t, r in rows if t["learned"] == "W"]
    assert (len(lost), len(won), len(rows)) == (19, 958, 1024)
    assert all(r[f"held_{n}"] == "1" for r in lost for n in retention.BEFORE)
    assert [sum(int(r[f"fit_{n}"]) for r in lost) for n in retention.BEFORE[1:]] == [19, 6, 0, 0]
    assert [round(median(float(r["down_deg_74"]) for r in group), 1) for group in (lost, won)] == [
        16.9,
        3.4,
    ]
    assert round(median(float(r["tip_z_mm_82"]) for r in lost), 1) == -53.2


def test_downward_tilt_uses_the_hand_frame():
    hand = np.diag([1, -1, -1, 1]).astype(float)
    axis = np.array([3**0.5 / 2, 0, -0.5])
    assert retention.degrees_below(hand, axis) == pytest.approx(30)
    assert retention.degrees_below(hand, -axis) == pytest.approx(-30)
    hand[:3, 2] = [0.5, 0, 3**0.5 / 2]
    assert retention.degrees_below(hand, axis) == pytest.approx(0, abs=1e-10)


def test_diagnostics_require_a_matched_parent_and_use_state_after_command_81():
    ep = {"seed": 123, "outcome": "truncated"}
    rec = {
        "episode": ep,
        "tip": [[0, 0, (i + 1) / 1000] for i in range(100)],
        "end": None,
    }
    ref = {
        "episode": logs.digest(ep),
        "seed": 123,
        "success": 0,
        "target": True,
        "updated": False,
        "error_mm": [2.4, -4.5],
        "lag_mm": 4.5,
    }
    env = SimpleNamespace(
        target=np.eye(4),
        updated=False,
        error=np.array(ref["error_mm"]),
        measurement=True,
        half=[0.1, 0.02, 0.02],
        samples={n: {"fit": 0, "held": 1} for n in retention.BEFORE},
    )
    row = retention.summarize(1, env, ref, rec)
    assert (row["tip_z_mm_82"], row["length_mm"], row["width_mm"]) == (81, 200, 40)
    assert (row["held_74"], row["fit_74"]) == (1, 0)
    with pytest.raises(ValueError, match="retention replay"):
        retention.summarize(1, env, dict(ref, seed=7), rec)
    with pytest.raises(ValueError, match="alignment estimates"):
        retention.summarize(1, env, dict(ref, lag_mm=2.4), rec)
    env.samples[74]["fit"] = 1
    with pytest.raises(ValueError, match="alignment estimates"):
        retention.summarize(1, env, ref, rec)
