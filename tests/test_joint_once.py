"""Check the first-frame comparison against actual compiled sources and artificial outcomes."""

from dataclasses import asdict

import pytest

from evaluator import sandbox
from joint.aperture import fit, once
from search import logs


def test_only_schedule_changes_from_original_slot_two():
    candidate = once.program()
    selection = logs.read(once.d.RECEIPTS["search"])["data"]
    a = selection["screen"][2]
    b = selection["screen"][5]
    assert b["policy"] == sandbox.identifier(candidate) != a["policy"]
    assert a["fit"] == asdict(once.MULTI)
    assert a["fit"] | {"window": 0} == b["fit"] == asdict(once.SINGLE)
    assert fit.WINDOWS[b["fit"]["window"]] == (1,)
    assert fit.WINDOWS[a["fit"]["window"]] == (1, 7, 17, 28, 36, 46)
    selected = fit.compile_policy(once.d.bases(logs.read(once.d.LOCK))["selected"], once.MULTI)
    assert candidate.rsplit(b"\nact =", 1)[0] == selected.rsplit(b"\nact =", 1)[0]


def test_pickup_hash_keeps_state_after_command_46_but_ignores_47(monkeypatch, tmp_path):
    ep = {"actions": list(range(50)), "state_hashes": list(range(51))}
    monkeypatch.setattr(once.diagnose, "trajectory", lambda *args: {"episode": ep})
    before = once.pickup(tmp_path, 42, "a")
    ep["actions"][46] = 900
    ep["state_hashes"][47] = 900
    assert once.pickup(tmp_path, 42, "a") == before
    ep["state_hashes"][46] = 900
    assert once.pickup(tmp_path, 42, "a") != before


def test_diagnostic_preserves_panel_order_scores_faults_and_counts_mismatches(
    tmp_path, monkeypatch
):
    layouts = {str(s): f"hash{s}" for s in range(1, 6)}
    panels = {
        "original": ([3, 1, 2], {"layouts": layouts}, {"policy": "p", "outcomes": "WW-"}),
        "independent": ([5, 4], {"layouts": layouts}, {"policy": "p", "outcomes": "--"}),
    }
    cases = {
        "original": {str(s): {"reset": [s, s], "prefix": str(s)} for s in (3, 2)},
        "independent": {},
    }

    def mock_batch(self, tag, seeds, entries):
        assert tag == "test" and seeds == [3, 2] and set(entries) == {"once"}
        self.layouts = layouts
        return {"once": [{"win": 0, "error": 1, "steps": 10}, {"win": 1, "error": 0, "steps": 94}]}

    monkeypatch.setattr(once.runner.Ledger, "batch", mock_batch)
    monkeypatch.setattr(once.measure, "reset", lambda _, s: (s, s))
    monkeypatch.setattr(once, "pickup", lambda _, s, p: "2")
    monkeypatch.setattr(once, "estimate", lambda _, s: None)
    _, data = once.reconstruct(tmp_path, panels, "ref", cases)
    first = data["panels"]["original"]
    assert first["layout"] == [1, 3]
    assert first["multi"]["outcomes"] == "W-"
    assert first["single"]["outcomes"] == "EW"
    assert first["single"]["errors"] == 1
    assert first["paired"]["gains"] == first["paired"]["losses"] == 1
    assert first["pickup_mismatches"] == [3]
    assert data["panels"]["independent"] is None
    cases["original"] = dict(reversed(cases["original"].items()))
    with pytest.raises(ValueError, match="panel order"):
        once.reconstruct(tmp_path, panels, "ref", cases)
    cases["original"] = dict(reversed(cases["original"].items()))
    cases["original"]["2"]["reset"] = [5, 5]
    with pytest.raises(ValueError, match="same camera"):
        once.reconstruct(tmp_path, panels, "ref", cases)
