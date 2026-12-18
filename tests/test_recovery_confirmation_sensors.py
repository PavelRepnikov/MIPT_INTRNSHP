import math

import numpy as np
import pytest

from recovery.confirmation import sensors


def trial(outcome, steps=6, motion="a", prefix="a"):
    return {
        "scene": "1234",
        "index": "9",
        "reset": "frame",
        "outcome": outcome,
        "steps": str(steps),
        "motion": motion,
        "prefix": prefix,
        "exception": "KeyError",
        "line": "151",
    }


def flags(**attrs):
    return {
        "index": "9",
        "scene": "1234",
        "reset": "frame",
        "peg": "1",
        "face": "1",
        "target": "0",
        "square": "1",
        "separation_mm": "",
        **attrs,
    }


def test_only_translation_enters_separation(monkeypatch):
    x = np.eye(4)
    x[:3, 3] = [0.1, 0.1, 0.3]
    y = np.eye(4)
    y[:2, :2] *= -1
    y[:3, 3] = [0.103, 0.104, 0.3]

    def alternate(obs, face, half, *, square):
        assert square
        return y

    monkeypatch.setattr(
        sensors.vision, "landmarks", lambda *a: {"face": x, "half": None, "target": x}
    )
    monkeypatch.setattr(sensors.vision, "peg_opening", alternate)
    assert float(sensors.separation(None)) == 5
    y[0, 3] = math.nan
    with pytest.raises(ValueError, match="separation"):
        sensors.separation(None)


def test_disjoint_groups_keep_empty_cases_and_failed_motions():
    error = trial("policy_error")
    clean = trial("truncated", steps=100, motion="long")
    groups = sensors.summary([(error, clean)], [flags()])
    assert groups["all"] == groups["square"]
    assert groups["both"]["assigned"] == 0 and groups["both"]["median_mm"] is None
    assert groups["square"]["fault_to_win"] == 0 and groups["square"]["continued"] == 1
    assert groups["square"]["original_key_errors"] == groups["square"]["fault_to_miss"] == 1
    win = trial("success")
    lost = sensors.summary([(win, clean)], [flags(target="1", separation_mm="0.35")])
    assert lost["both"]["median_mm"] == 0.35
    assert lost["both"]["lost_indices"] == [9]
    gap = trial("interrupted")
    gap["reset"] = ""
    missing = sensors.summary([(win, gap)], [flags(square="0")])
    assert missing["neither"]["incomplete"] == 1 and not missing["all"]["lost"]


@pytest.mark.parametrize(
    "attrs,issue",
    [
        ({"scene": "123"}, "match"),
        ({"face": "0"}, "flags"),
        ({"peg": "0"}, "flags"),
        ({"target": "1"}, "distance"),
        ({"target": "1", "separation_mm": "nan"}, "distance"),
        ({"separation_mm": "1.0"}, "distance"),
    ],
)
def test_sensor_provenance_and_coverage(attrs, issue):
    t = trial("truncated")
    with pytest.raises(ValueError, match=issue):
        sensors.summary([(t, t)], [flags(**attrs)])
    with pytest.raises(ValueError, match="match"):
        sensors.summary([(t, t, t, {**t, "reset": "other"})], [flags()])
