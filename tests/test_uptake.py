"""Exercise the held-peg measurement extension without opening a simulator."""

import copy
import json
from types import SimpleNamespace

import pytest

from report import diagnostics
from report import uptake_eval as ev
from report import uptake_plan as plan
from search import logs
from study.rollouts import LOST


def test_new_call_and_reuse_are_distinguishable():
    assert plan.origin("phase", 4, "place", True, True) == "retained"
    assert plan.origin("phase", 4, "place", False, True) == "introduced"
    assert plan.origin("phase", 4, "place", True, False) == "removed"
    assert plan.origin("phase", 4, "place", False, False) == "absent"
    assert plan.origin("phase", 3, None, False, True) == "founder"
    assert plan.origin("fresh", 5, None, False, True) == "fresh"
    with pytest.raises(ValueError, match="locked place"):
        plan.origin("phase", 5, "grasp", False, True)


def test_same_matched_reset_required_on_resume_and_in_audit(tmp_path):
    source = tmp_path / "source"
    base = source / plan.TASK / "starts"
    base.mkdir(parents=True)
    file = base / "4.bin"
    file.write_bytes(b"frame")
    journal = SimpleNamespace(
        path=tmp_path / "target", saved={"count": 0, "pending": None}, readonly=False
    )
    ev.match_resets(source, journal, [4])
    journal.readonly = True
    ev.match_resets(source, journal, [4])
    file.write_bytes(b"altered")
    with pytest.raises(ValueError, match="public reset"):
        ev.match_resets(source, journal, [4])


def record():
    return {
        "success": False,
        "policy": "a",
        "episode": {
            "task": plan.TASK,
            "seed": 44,
            "reset_sensor_hash": "obs",
            "layout_hash": "layout",
            "actions": [[1.0], [2.0]],
            "state_hashes": ["a", "b", "c"],
            "milestones": {},
            "outcome": "truncated",
        },
    }


def test_missing_changed_and_unequal_prefixes_are_different():
    earlier = record()
    other = copy.deepcopy(earlier)
    assert ev.paired(earlier, other) == (2, False)
    assert ev.paired(earlier, LOST) == (None, None)
    other["episode"]["actions"][-1] = [0.0]
    other["episode"]["state_hashes"][-1] = "z"
    assert ev.paired(earlier, other) == (1, True)
    other["episode"]["actions"].pop()
    other["episode"]["state_hashes"].pop()
    assert ev.paired(earlier, other) == (1, True)
    other["episode"]["state_hashes"][1] = "y"
    with pytest.raises(ValueError, match="prefix"):
        ev.paired(earlier, other)
    other["episode"]["reset_sensor_hash"] = "different"
    with pytest.raises(ValueError, match="input"):
        ev.paired(earlier, other)


def test_matched_lost_attempt_is_never_reclassified_as_action_change(tmp_path, monkeypatch):
    item = {
        "job": "job",
        "scene": 44,
        "policy": "a",
        "slot": 4,
        "steps": 2,
        "outcome": "truncated",
        "events": {},
    }
    hidden = {**item, "policy": "b", "original": "a", "outcome": "interrupted", "steps": 0}
    monkeypatch.setattr(ev.race_plan, "ROOT", tmp_path / "full")
    monkeypatch.setattr(ev, "ROOT", tmp_path / "masked")
    for folder, data in (("full", record()), ("masked", LOST)):
        path = tmp_path / folder / "development" / "job" / "4"
        path.mkdir(parents=True)
        logs.write(path / "44.json", data)
    locked = {"proposals": [{"policy": "a", "mask": "b"}], "panels": {plan.TASK: [44]}}
    values = ev.measurements(locked, [item], [hidden])
    assert len(values) == 1 and values[0]["changed"] is None
    outcome = ev.program(values)
    assert outcome["matched"] == outcome["action_change"] == 0 and outcome["masked_lost"] == 1
    with pytest.raises(ValueError, match="all full"):
        ev.measurements(locked, [item], [])


def make_sample():
    proposals = []
    for arm in ev.METHODS:
        for i in range(1, 31):
            j = f"{arm}-{i}"
            base = {
                "job": j,
                "method": arm,
                "repetition": i,
                "policy": "base",
                "mask": "base",
                "slot": 1,
                "direct": False,
                "selected": True,
                "allowed": None,
                "anchor": None,
                "origin": "founder",
            }
            proposals.append(base)
            if arm == "phase" and i < 3:
                proposals.append(
                    {
                        **base,
                        "policy": "original",
                        "mask": "hidden",
                        "slot": 4,
                        "direct": True,
                        "selected": False,
                        "anchor": 1,
                        "origin": "introduced",
                        "allowed": "place",
                    }
                )
    panels = {plan.TASK: list(range(40))}
    frozen = {
        "proposals": proposals,
        "panels": panels,
        "schedule": [{"original": "original"}],
        "episodes": 40,
    }
    pairs = []
    for policy in ("base", "original"):
        for j in panels[plan.TASK]:
            changed = policy == "original" and j <= 5
            lost = changed and j == 4
            pairs.append(
                {
                    "policy": policy,
                    "mask": "base" if policy == "base" else "hidden",
                    "scene": j,
                    "common": None if lost else 1 if changed else 2,
                    "changed": None if lost else changed,
                    "full_steps": 2,
                    "masked_steps": 0 if lost else 2,
                    "full_outcome": "success" if changed and j < 5 else "truncated",
                    "masked_outcome": "interrupted"
                    if lost
                    else "success"
                    if changed and j == 5
                    else "truncated",
                    "full_lift": True,
                    "masked_lift": not lost,
                    "full_entry": False,
                    "masked_entry": False,
                }
            )
    return frozen, pairs


def test_weight_within_each_job_and_retain_shared_founders_and_discarded_edits():
    frozen, pairs = make_sample()
    report, slots, edits, jobs = ev.summarize(frozen, pairs)
    assert len(slots) == 62 and len(edits) == 2 and len(jobs) == 60
    assert report["edits"]["introduced"]["interaction"] == 8
    phase = report["methods"]["phase"]
    assert phase["programs"]["positive"] == phase["archives"]["four"] == 2
    assert phase["selected"]["motion"] == 0
    assert phase["direct"]["full_only"] == 10 and phase["direct"]["masked_only"] == 2
    assert phase["direct"]["loss_to_missing"] == 2
    assert report["unique"]["direct"]["loss_to_missing"] == 1
    assert report["differences"]["mean_pp"]["blocks_pp"][:3] == [5, 5, 0]
    assert report["differences"]["positive"]["ties"] == 28
    assert report["differences"]["positive"]["effect_pp"] == pytest.approx(200 / 30)
    assert report["unique"]["all"]["assigned"] == 80
    with pytest.raises(ValueError, match="program panel"):
        ev.summarize(frozen, pairs[:-1])


def test_archive_tables_require_the_same_full_runs(tmp_path, monkeypatch):
    frozen, pairs = make_sample()
    planfile = tmp_path / "plan.json"
    logs.write(planfile, frozen)
    monkeypatch.setattr(ev, "PLAN", planfile)
    source = tmp_path / "validation"
    source.mkdir()
    out = tmp_path / "out"
    costs = {"full_seal": "old", "episodes": 40, "requests": 0, "reused": 80, "policies": 1}
    full = [
        {
            "task": plan.TASK,
            "scene": r["scene"],
            "steps": r["full_steps"],
            "policy": r["policy"],
            "outcome": r["full_outcome"],
            "events": json.dumps({"lifted": 1}),
        }
        for r in pairs
    ]
    diagnostics._json(source / "summary.json", {"usage": {"seal": "old"}})
    diagnostics._csv(source / "trials.csv", full)
    ev.tables(out, frozen, pairs, costs)
    ev.verify_tables(source, out)
    f = source / "trials.csv"
    f.write_text(f.read_text().replace("success", "truncated", 1))
    with pytest.raises(ValueError, match="same validation"):
        ev.verify_tables(source, out)
