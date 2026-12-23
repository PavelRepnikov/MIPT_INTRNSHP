"""The offline monitor can disprove a report without steering any trial."""

import pytest

from contrast import evidence, reach, signals, timeline
from discovery import probes, sensors
from evaluator import simulator as sim
from tests.test_discovery_program import Sensors

BASE = """def act(obs):
    step = mem.get("step", 0)
    mem["step"] = step + 1
    return [0]*7
"""
NEW = """def act(obs):
    step = mem.get("step", 0)
    mem["step"] = step + 1
    if step == 1:
        trace(255,1,0)
        return [1]*7
    else:
        if step > 8:
            trace(255,0,1)
    return [0]*7
"""


def test_hit_subset_and_actual_commands(monkeypatch):
    monkeypatch.setattr(sim, "metadata", lambda *_: {})
    parsed = reach.instrument(BASE, NEW)
    assert parsed["eligible"] == len(parsed["sites"]) == 6
    env = Sensors(stop=3, success=True)
    env.capture = {}
    ep = sensors.evaluate(env, signals.bind(NEW, 0), 1, probe=True)
    actions = ep["episode"]["actions"]
    assert actions == [[0] * 7, [1] * 7, [0] * 7]
    observed = reach.source(0, parsed)
    with probes.worker(sim.PEG, observed) as shadow:
        for _ in range(4):
            shadow.observe(env.obs)
        trace = reach.encode(shadow.finish(actions), 3)
        lost = reach.encode(shadow.finish([[0] * 7] * 3), 3)
    assert lost["changes"] == [] and reach.decode(lost, 3, 6) is None
    data = reach.decode(trace, 3, 6)
    assert data[0] == data[2] and data[0] != data[1]
    assert data[1] & 1 and not data[1] & 2
    job = {
        "unit": "sample",
        "task": "peg",
        "stage": "fork",
        "index": 1,
        "record": "a",
        "arm": "standard",
        "version": "C.0",
        "steps": 3,
    }
    obs = reach.describe(job, {**parsed, "variants": {"C.0": "id"}}, trace, ep, {"run_at": "1"})
    assert obs["report_at"] == 1 and obs["report_steps"] == obs["same_steps"] == 1
    assert obs["report_sites"] == 2 and obs["branch_hit"] == 2
    assert obs["edit_on_run"] and obs["branch_on_run"]
    assert obs["edit_hit"] < obs["edit_sites"]
    assert obs["camera_at"] is None
    bad = {"changes": [[0, "0" * 30], [0, "0" * 29 + "1"]], "status": "matched", "seconds": 0}
    with pytest.raises(ValueError, match="increasing"):
        reach.decode(bad, 3, 6)


def test_mask_width_and_clipping():
    assert reach.signal([(2**20 - 1) / 1024] * 6) == 2**120 - 1
    with pytest.raises(ValueError, match="exact words"):
        reach.signal([1 / 8192] * 6)
    text = "def act(obs):\n" + "".join(f"    x={i}\n" for i in range(278))
    text += "    trace(255,1,-1)\n    return [0]*7\n"
    parsed = reach.instrument(BASE, text)
    assert len(parsed["sites"]) == 108 and parsed["eligible"] == 279
    assert parsed["sites"][0]["kind"] == "trace255"


def encode(task, *entries):
    return timeline.encode(task, {k: k in entries for k in timeline.FIELDS[task]})


def test_placement_loss_and_alignment_to_preaction_reports():
    job = {
        "unit": "x",
        "task": "assembly",
        "stage": "test",
        "arm": "paired",
        "version": "G.1",
        "index": 1,
        "record": "r",
        "steps": 4,
        "milestones": "piece_1_lifted=1 first_piece_assembled=2 lost_insert=3",
    }
    tape = bytes(
        [
            encode("assembly", k)
            for k in ("piece_1_lifted", "first_piece_assembled", "-", "first_piece_assembled")
        ]
    )
    detail = {"frames": tape.hex(), "states": 5}
    info = timeline.alignment(
        job, detail, {"record": "r", "run_at": "0", "witness_at": "1", "effect_at": "2"}
    )
    assert info["run_next"] is None and info["witness_lift"] == 1
    assert info["effect_lift"] == 0 and info["effect_next"] == 1 and info["by_effect_lift"] == 1
    assert info["new_after_run_next"] == 1 and info["steps_next"] == 2
    job["milestones"] = job["milestones"].replace("lost_insert=3", "lost_insert=4")
    with pytest.raises(ValueError, match="loss"):
        timeline.frames(job, detail)


def test_archive_allowlist_is_scoped_to_stage():
    sample = "case-10/repeat-05/validation/assembly/episodes/10/" + "a" * 64 + ".json"
    assert evidence.allowed("validation", sample, set())
    assert not evidence.allowed("test", sample, set())
    assert not evidence.allowed("validation", "../" + sample, set())
    assert not evidence.allowed("validation", sample.replace("case-10", "case-11"), set())
    assert not evidence.allowed("test", "manifest.json", set())
