from types import SimpleNamespace

import pytest

from evaluator import sandbox
from report import bundle
from search import logs
from study import workflow
from tests.test_main_bundle import hashes, sample
from wrist import probe, protocol

TRACK = b"""def grasp():
    return robot.track_peg(obs, grip, half)
def place(obs, mem, tick, cycle):
    # Image from the gripper.
    peg = robot.track_peg(obs, mem['grip'], mem['half'])
    return robot.hold(obs) if peg is None else robot.move(obs, peg)
"""


def test_preserves_calls_and_hides_only_in_placement():
    status, variant = probe.transform(TRACK)
    assert status == "probe"
    assert variant == TRACK.replace(
        b"peg = robot.track_peg(obs, mem['grip'], mem['half'])",
        b"peg = (robot.track_peg(obs, mem['grip'], mem['half']), None)[1]",
    )
    other = TRACK.replace(b"peg = robot.track_peg", b"peg = robot.other")
    assert probe.transform(other) == ("absent", None)
    nested = TRACK.replace(b"mem['half']", b"robot.track_peg(obs, grip, half)")
    assert probe.transform(nested) == ("unsupported", None)


def _plan():
    sources = {
        "a": TRACK,
        "b": TRACK,
        "c": b"def place(obs, mem, tick, cycle): return robot.hold(obs)",
        "d": None,
    }
    jobs = [
        SimpleNamespace(key=k, condition="phase", repetition=i) for i, k in enumerate(sources, 1)
    ]
    choices = {
        k: {"policy": sandbox.identifier(src) if src else None, "slot": 4 if src else None}
        for k, src in sources.items()
    }
    programs, schedule = probe.build(jobs, choices, lambda key, _: sources[key])
    return {"scenes": [0, 1], "programs": programs, "schedule": schedule}


def test_deduplicates_both_sides_and_records_absent_helpers_as_structural_zero():
    plan = _plan()
    assert [r["status"] for r in plan["programs"]] == ["probe", "probe", "absent", "empty"]
    assert len(plan["schedule"]) == 2 and all(r["job"] == "a" for r in plan["schedule"])
    cases = []
    for item in plan["schedule"]:
        full = item["condition"] == "full"
        for scene in plan["scenes"]:
            win = full and scene == 0
            cases.append(
                {
                    "scene": scene,
                    "policy": item["policy"],
                    "lift": True,
                    "entry": win,
                    "fault": not full and not scene,
                    "lost": False,
                    "native": win,
                    "outcome": "success" if win else "truncated",
                }
            )

    def fetch(item, scene):
        hidden = item["condition"] == "hide_peg"
        return {
            "actions": [[0], [int(hidden and scene == 0)]],
            "state_hashes": ["same", "also", "last"],
            "reset_sensor_hash": "same",
        }

    rows, paired = probe.compare(plan, cases, fetch)
    assert len(rows) == len(paired) == 4
    stats = probe.summarize(rows, len(plan["scenes"]))["phase"]
    assert stats["targeted_positions"] == 4 and stats["full_native"] == 2
    assert stats["positive"] == stats["changed_programs"] == 2
    assert stats["effect_pp"] == 25
    assert stats["bounds_pp"] == [25, 25]
    assert stats["loss_to_fault"] == 2
    assert rows[-1]["full_native"] is None and rows[-1]["net"] == 0
    with pytest.raises(ValueError, match="coverage"):
        probe.compare(plan, cases[:-1], fetch)
    with pytest.raises(ValueError, match="coverage"):
        probe.compare(plan, cases + [cases[0]], fetch)


def test_removal_bounds_keep_losses_and_unsupported_rewrites():
    rows = [
        {"arm": "wrist", "status": "empty", "net": 0},
        {"arm": "wrist", "status": "unsupported", "net": None},
    ]
    stats = probe.summarize(rows, 32)["wrist"]
    assert stats["effect_pp"] is None
    assert stats["bounds_pp"] == [-50, 50]


def test_changed_states_make_the_motion_check_fail():
    a = {"state_hashes": ["start", "one"], "reset_sensor_hash": "x", "actions": [[0]]}
    assert probe.commands(a, {**a, "actions": [[0], [1]]}) == (None, True)
    with pytest.raises(ValueError, match="prefix"):
        probe.commands(a, {**a, "state_hashes": ["start", "changed"]})


def test_separate_journal_allowlists():
    path = "search/PegInsertionSide-v1/123/wrist/slots/0001/request.json"
    assert bundle.allowed("search", path, wrist=True)
    assert not bundle.allowed("search", path)
    assert not bundle.allowed("search", path.replace("wrist", "clearance"), wrist=True)
    assert not bundle.allowed("search", path.replace("PegInsertionSide-v1", "ToolHang"), wrist=True)
    assert not bundle.allowed("search", path.replace("request.json", ".env"), wrist=True)
    assert not bundle.allowed("search", path.replace("wrist", "../phase"), wrist=True)
    assert bundle.allowed(
        "development", "development/PegInsertionSide-v1/0/wrist/3/8.json", wrist=True
    )


def test_feedback_transport_roundtrip(tmp_path, monkeypatch):
    root, copy, parts = tmp_path / "a", tmp_path / "b", tmp_path / "parts"
    program = sample(root)
    directory = program.parents[2]
    directory.rename(directory.with_name("wrist"))
    identity = {"plan": {"test": True}, "id": protocol.ID}
    logs.write(root / "manifest.json", {"identity": identity})
    monkeypatch.setattr(protocol, "identity", lambda **kw: identity)
    for name in workflow.STAGES:
        bundle.pack(root, name, parts)
    bundle.restore(parts, copy)
    assert hashes(root) == hashes(copy)
    logs.write(root / "manifest.json", {"identity": {**identity, "plan": {}}})
    with pytest.raises(ValueError, match="Different local record"):
        bundle.check(parts, against=root)
    with pytest.raises(ValueError, match="registration"):
        bundle._identity(root)
